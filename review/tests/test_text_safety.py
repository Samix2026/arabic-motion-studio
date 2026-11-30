"""Arabic text-safety attribution: pure unit tests (synthetic frames and traces).

Run:  python3 -m unittest discover -s review/tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)

from review import text_safety as ts  # noqa: E402

W, H, MARGIN, FPS = 1920, 1080, 100, 30


def _frame(rects):
    buf = bytearray([250]) * (W * H)
    for x0, y0, x1, y1 in rects:
        for y in range(y0, y1):
            buf[y * W + x0:y * W + x1] = bytes([20]) * (x1 - x0)
    return bytes(buf)


def _doc(elements, alphas, boxes):
    """elements: {key: reason}; alphas: {key: a}; boxes: {key: (x, y, w, h)} (constant)."""
    tracks, bx = {}, {}
    for key, a in alphas.items():
        tracks[key + ".alpha"] = [[0, a]]
    for key, (x, y, w, h) in boxes.items():
        bx[key] = {"x": [[0, x]], "y": [[0, y]], "w": [[0, w]], "h": [[0, h]]}
    return {"fps": FPS, "elements": [{"key": k, "reason": r} for k, r in elements.items()],
            "tracks": tracks, "boxes": bx}


def _attribute(html, doc, rects, idx=10, scene="s1"):
    root, _scripts, styles = ts.parse_html(html)
    rules = ts._css_rules("\n".join(styles))
    geo = ts.TraceGeometry(doc, root)
    return ts.frame_margin_findings(idx, _frame(rects), width=W, height=H, margin=MARGIN,
                                    geometry=geo, rules=rules, scene=scene, fps=FPS)


def _page(body, style=""):
    return ('<!doctype html><html lang="ar"><head><style>%s</style></head><body>'
            '<div id="root">%s</div></body></html>' % (style, body))


class MarginRunTests(unittest.TestCase):
    def test_pixel_rule_matches_legacy_margin(self):
        # x < 100 and x > 1820 violate; 100 and 1820 are inside the margin.
        for x, violating in ((99, True), (100, False), (1820, False), (1821, True)):
            runs = ts.margin_runs(_frame([(x, 300, x + 1, 301)]), W, H, MARGIN)
            self.assertEqual(bool(runs), violating, "x=%d" % x)

    def test_chrome_band_is_excluded(self):
        self.assertEqual(ts.margin_runs(_frame([(1850, 40, 1860, 60)]), W, H, MARGIN), [])

    def test_clusters_join_adjacent_overlapping_runs(self):
        runs = [(300, 1850, 1860), (301, 1855, 1870), (320, 1850, 1851)]
        clusters = ts.cluster_runs(runs)
        self.assertEqual(sorted(len(c) for c in clusters), [1, 2])


def _original_margin_runs(buf, width, height, margin, top=110, bottom=990):
    """Verbatim copy of margin_runs before safe zones existed: the landscape oracle."""
    import re
    runs = []
    dark = re.compile(rb"[\x00-\x81]+")
    right_start = width - margin + 1
    for y in range(max(0, top), min(bottom, height)):
        row = buf[y * width:(y + 1) * width]
        for m in dark.finditer(row[:margin]):
            runs.append((y, m.start(), m.end() - 1))
        for m in dark.finditer(row[right_start:]):
            runs.append((y, right_start + m.start(), right_start + m.end() - 1))
    return runs


def _canvas(w, h, bg, rects, ink):
    buf = bytearray([bg]) * (w * h)
    for x0, y0, x1, y1 in rects:
        for y in range(y0, y1):
            buf[y * w + x0:y * w + x1] = bytes([ink]) * (x1 - x0)
    return bytes(buf)


PW, PH = 1080, 1920
NAVY_ACTIVE, PAPER, NAVY, WHITE = 22, 245, 32, 255   # approximate luma of #0A182A, #F7F5F0, #0D2340, #FFF


def _social_meta(**platforms):
    return {"profile": "social-short", "outputs": {"platforms": platforms}}


class LandscapeRegressionTests(unittest.TestCase):
    """The landscape rule must be byte-for-byte what it was before safe zones."""

    FRAMES = [
        [],
        [(1850, 40, 1860, 60)],                      # chrome band (top)
        [(10, 1000, 60, 1070)],                       # chrome band (bottom)
        [(99, 300, 100, 301), (1821, 300, 1822, 301)],
        [(100, 300, 101, 301), (1820, 300, 1821, 301)],
        [(0, 109, 1920, 112), (0, 988, 1920, 991)],   # band edges, full-width rows
        [(500, 400, 1400, 700)],                      # interior only
        [(0, 0, 1920, 1080)],                         # everything dark
        [(50, 200, 1890, 260), (1700, 500, 1920, 520), (0, 700, 30, 980)],
    ]

    def test_default_zone_is_the_legacy_rule(self):
        self.assertEqual(ts.resolve_safe_zone(None, W, H),
                         {"left": 100, "right": 100, "top": 0, "bottom": 0, "exempt_top": 110,
                          "exempt_bottom": 90, "ink": "auto", "status": "default"})

    def test_landscape_meta_never_changes_the_zone(self):
        meta = _social_meta(tiktok={"enabled": True, "safe_zone": {"top": 300, "bottom": 600, "side": 200}})
        self.assertEqual(ts.resolve_safe_zone(meta, W, H), ts.resolve_safe_zone(None, W, H))

    def test_runs_match_original_implementation(self):
        zone = ts.resolve_safe_zone(None, W, H)
        for rects in self.FRAMES:
            buf = _frame(rects)
            self.assertEqual(ts.zone_runs(buf, W, H, zone), _original_margin_runs(buf, W, H, MARGIN), rects)
            self.assertEqual(ts.margin_runs(buf, W, H, MARGIN), _original_margin_runs(buf, W, H, MARGIN), rects)

    def test_legacy_margin_runs_bands_still_honoured(self):
        buf = _frame([(10, 50, 20, 1070)])
        self.assertEqual(ts.margin_runs(buf, W, H, MARGIN, top=0, bottom=1080),
                         _original_margin_runs(buf, W, H, MARGIN, top=0, bottom=1080))

    def test_findings_identical_with_and_without_default_zone(self):
        html = _page('<p id="t">نص</p><div id="bar" style="background:#141413"></div>')
        doc = _doc({"t": "animated", "bar": "animated"}, {"t": 1, "bar": 1},
                   {"t": (1850, 300, 60, 60), "bar": (20, 500, 60, 60)})
        root, _s, styles = ts.parse_html(html)
        rules = ts._css_rules("\n".join(styles))
        buf = _frame([(1850, 300, 1900, 360), (20, 500, 80, 560), (1880, 600, 1920, 640)])
        kw = dict(width=W, height=H, margin=MARGIN, geometry=ts.TraceGeometry(doc, root),
                  rules=rules, scene="s1", fps=FPS)
        self.assertEqual(ts.frame_margin_findings(10, buf, **kw),
                         ts.frame_margin_findings(10, buf, zone=ts.resolve_safe_zone(None, W, H), **kw))


class PortraitZoneTests(unittest.TestCase):
    def test_portrait_default_scans_full_frame_between_chrome_bands(self):
        zone = ts.resolve_safe_zone(None, PW, PH)
        self.assertEqual((zone["left"], zone["right"], zone["exempt_top"], zone["exempt_bottom"], zone["ink"]),
                         (56, 56, 200, 320, "auto"))
        buf = _canvas(PW, PH, PAPER, [(10, 1500, 40, 1540)], NAVY)
        self.assertEqual(_original_margin_runs(buf, PW, PH, 56), [])     # missed before (y > 990)
        z = dict(zone, ink=ts.frame_ink(buf, zone["ink"]))
        self.assertTrue(ts.zone_runs(buf, PW, PH, z))

    def test_portrait_text_inside_margin_is_clean(self):
        zone = ts.resolve_safe_zone(None, PW, PH)
        buf = _canvas(PW, PH, PAPER, [(100, 1500, 980, 1540)], NAVY)
        self.assertEqual(ts.zone_runs(buf, PW, PH, dict(zone, ink=ts.frame_ink(buf, "auto"))), [])

    def test_portrait_chrome_bands_are_exempt(self):
        zone = ts.resolve_safe_zone(None, PW, PH)
        buf = _canvas(PW, PH, PAPER, [(10, 60, 300, 120), (10, 1700, 300, 1760)], NAVY)
        self.assertEqual(ts.zone_runs(buf, PW, PH, dict(zone, ink="dark")), [])

    def test_portrait_chrome_bands_scale_with_resolution(self):
        # 720x1280 is 2/3 of 1080x1920
        zone = ts.resolve_safe_zone(None, 720, 1280)
        self.assertEqual((zone["exempt_top"], zone["exempt_bottom"]),
                         (round(200 * 1280 / 1920), round(320 * 1280 / 1920)))


class InkPolarityTests(unittest.TestCase):
    def test_auto_picks_light_ink_on_dark_field(self):
        self.assertEqual(ts.frame_ink(_canvas(PW, PH, NAVY_ACTIVE, [], WHITE), "auto"), "light")
        self.assertEqual(ts.frame_ink(_canvas(PW, PH, PAPER, [], NAVY), "auto"), "dark")

    def test_explicit_polarity_is_kept(self):
        self.assertEqual(ts.frame_ink(_canvas(PW, PH, PAPER, [], NAVY), "light"), "light")

    def test_white_text_on_navy_outside_margin_is_found(self):
        zone = ts.resolve_safe_zone(None, PW, PH)
        buf = _canvas(PW, PH, NAVY_ACTIVE, [(1040, 900, 1075, 960)], WHITE)
        runs = ts.zone_runs(buf, PW, PH, dict(zone, ink=ts.frame_ink(buf, "auto")))
        self.assertTrue(runs)
        self.assertTrue(all(x0 > PW - 56 for _y, x0, _x1 in runs))

    def test_dark_field_alone_is_not_ink(self):
        # The old dark-ink rule read a dark background itself as ink.
        buf = _canvas(PW, PH, NAVY_ACTIVE, [], WHITE)
        self.assertTrue(_original_margin_runs(buf, PW, PH, 56))
        zone = ts.resolve_safe_zone(None, PW, PH)
        self.assertEqual(ts.zone_runs(buf, PW, PH, dict(zone, ink=ts.frame_ink(buf, "auto"))), [])

    def test_navy_text_on_paper_is_found(self):
        zone = ts.resolve_safe_zone(None, PW, PH)
        buf = _canvas(PW, PH, PAPER, [(0, 900, 30, 960)], NAVY)
        self.assertTrue(ts.zone_runs(buf, PW, PH, dict(zone, ink=ts.frame_ink(buf, "auto"))))

    def test_portrait_finding_end_to_end_light_text(self):
        root, _s, styles = ts.parse_html(_page('<p id="t">نص</p>'))
        doc = _doc({"t": "animated"}, {"t": 1}, {"t": (1040, 900, 40, 60)})
        out = ts.frame_margin_findings(10, _canvas(PW, PH, NAVY_ACTIVE, [(1040, 900, 1075, 960)], WHITE),
                                       width=PW, height=PH, margin=56,
                                       geometry=ts.TraceGeometry(doc, root), rules=[], scene="s1",
                                       fps=FPS, zone=ts.resolve_safe_zone(None, PW, PH))
        self.assertEqual([(f["severity"], f["code"], f["side"]) for f in out], [("ERROR", "safe_margin", "right")])


class SocialZoneTests(unittest.TestCase):
    TIKTOK = {"top": 270, "bottom": 672, "left": 72, "right": 150, "status": "provisional"}
    REELS = {"top": 270, "bottom": 672, "left": 72, "right": 72, "status": "provisional"}

    def test_union_takes_max_per_side_and_drops_chrome_exemption(self):
        z = ts.resolve_safe_zone(_social_meta(tiktok={"enabled": True, "safe_zone": self.TIKTOK},
                                              instagram_reels={"enabled": True, "safe_zone": self.REELS}), PW, PH)
        self.assertEqual((z["top"], z["bottom"], z["left"], z["right"], z["exempt_top"], z["exempt_bottom"]),
                         (270, 672, 72, 150, 0, 0))
        self.assertEqual((z["status"], z["platforms"], z["ink"]),
                         ("provisional", ["instagram_reels", "tiktok"], "auto"))

    def test_verified_only_when_every_zone_is_verified(self):
        v = dict(self.TIKTOK, status="verified")
        self.assertEqual(ts.resolve_safe_zone(_social_meta(tiktok={"enabled": True, "safe_zone": v}),
                                              PW, PH)["status"], "verified")
        self.assertEqual(ts.resolve_safe_zone(_social_meta(tiktok={"enabled": True, "safe_zone": v},
                                                           instagram_reels={"enabled": True, "safe_zone": self.REELS}),
                                              PW, PH)["status"], "provisional")

    def test_disabled_platform_and_non_social_profile_are_ignored(self):
        default = ts.resolve_safe_zone(None, PW, PH)
        self.assertEqual(ts.resolve_safe_zone(_social_meta(tiktok={"enabled": False, "safe_zone": self.TIKTOK}),
                                              PW, PH), default)
        meta = _social_meta(tiktok={"enabled": True, "safe_zone": self.TIKTOK})
        meta["profile"] = "standard"
        self.assertEqual(ts.resolve_safe_zone(meta, PW, PH), default)

    def test_legacy_side_key_maps_to_both_sides(self):
        z = ts.resolve_safe_zone(_social_meta(x={"enabled": True, "safe_zone": {"top": 100, "side": 90, "bottom": 300}}),
                                 PW, PH)
        self.assertEqual((z["left"], z["right"]), (90, 90))

    def test_side_never_narrower_than_default_margin(self):
        z = ts.resolve_safe_zone(_social_meta(x={"enabled": True, "safe_zone": {"left": 10, "right": 10}}), PW, PH)
        self.assertEqual((z["left"], z["right"]), (56, 56))

    def test_invalid_values_raise(self):
        for bad in ({"top": -1}, {"left": "72"}, {"bottom": 1.5}, {"top": True}, {"top": 1000, "bottom": 920}):
            with self.assertRaises(ValueError, msg=bad):
                ts.resolve_safe_zone(_social_meta(t={"enabled": True, "safe_zone": bad}), PW, PH)

    def test_bottom_zone_and_rtl_right_inset(self):
        z = ts.resolve_safe_zone(_social_meta(tiktok={"enabled": True, "safe_zone": self.TIKTOK}), PW, PH)
        z = dict(z, ink="dark")
        def hit(rect):
            return bool(ts.zone_runs(_canvas(PW, PH, PAPER, [rect], NAVY), PW, PH, z))
        self.assertTrue(hit((400, 1400, 600, 1440)))     # under the platform caption UI (y >= 1248)
        self.assertTrue(hit((400, 100, 600, 140)))       # under the top UI (y < 270)
        self.assertTrue(hit((1000, 800, 1010, 840)))     # TikTok action rail (x > 930)
        self.assertFalse(hit((850, 800, 900, 840)))      # inside: right edge 899 < 930
        self.assertFalse(hit((200, 300, 880, 1200)))     # fully inside

    def _social_finding(self, status):
        z = ts.resolve_safe_zone(_social_meta(tiktok={"enabled": True, "safe_zone": dict(self.TIKTOK, status=status)}),
                                 PW, PH)
        root, _s, _st = ts.parse_html(_page('<p id="t">نص</p>'))
        doc = _doc({"t": "animated"}, {"t": 1}, {"t": (400, 1400, 200, 40)})
        return ts.frame_margin_findings(10, _canvas(PW, PH, PAPER, [(400, 1400, 600, 1440)], NAVY),
                                        width=PW, height=PH, margin=56, geometry=ts.TraceGeometry(doc, root),
                                        rules=[], scene="s1", fps=FPS, zone=z)

    def test_provisional_zone_keeps_text_error_with_zone_status(self):
        f = self._social_finding("provisional")
        self.assertEqual([(x["severity"], x["code"], x["side"], x["zone_status"]) for x in f],
                         [("ERROR", "safe_margin", "bottom", "provisional")])

    def test_verified_zone_keeps_text_error(self):
        f = self._social_finding("verified")
        self.assertEqual([(x["severity"], x["side"], x["zone_status"]) for x in f], [("ERROR", "bottom", "verified")])


class AttributionTests(unittest.TestCase):
    def test_visible_text_glyph_at_margin_is_error(self):
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"t": "animated"}, {"t": 1}, {"t": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"]) for x in f],
                         [("ERROR", "safe_margin", "text")])
        self.assertEqual(f[0]["owners"], ["t"])

    def test_dark_non_text_shape_is_not_blocking(self):
        f = _attribute(_page('<div id="bar" style="background:#141413"></div>'),
                       _doc({"bar": "animated"}, {"bar": 1}, {"bar": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([x["severity"] for x in f], ["INFO"])
        self.assertEqual(f[0]["classification"], "shape")

    def test_invisible_text_is_not_blocking(self):
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"t": "animated"}, {"t": 0}, {"t": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([x["severity"] for x in f], ["WARNING"])
        self.assertEqual(f[0]["classification"], "unattributed")

    def test_text_glyph_overhang_below_line_box_is_attributed_to_text(self):
        # Descenders extend ~6 px below the traced line box (bottom 360): still the text.
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"t": "animated"}, {"t": 1}, {"t": (1850, 300, 60, 60)}),
                       [(1850, 366, 1900, 372)])
        self.assertEqual([(x["severity"], x["classification"]) for x in f], [("ERROR", "text")])

    def test_shape_box_is_matched_exactly_not_padded(self):
        # The shape sits 10 px below a text box; text padding must not claim it.
        f = _attribute(_page('<p id="t">نص</p><div id="bar" style="background:#141413"></div>'),
                       _doc({"t": "animated", "bar": "animated"}, {"t": 1, "bar": 1},
                            {"t": (1850, 300, 60, 60), "bar": (1850, 370, 60, 20)}),
                       [(1850, 380, 1900, 386)])  # below the text pad (<=376): shape only
        self.assertEqual([(x["severity"], x["classification"]) for x in f], [("INFO", "shape")])

    def test_stale_box_of_invisible_element_is_not_blocking(self):
        # Trace boxes are reported even when an element is hidden; alpha 0 must win.
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"t": "animated"}, {"t": 0}, {"t": (1700, 100, 220, 400)}),
                       [(1850, 300, 1900, 360)])
        self.assertNotIn("ERROR", [x["severity"] for x in f])

    def test_traced_video_is_a_shape_not_a_container(self):
        # Bright footage at the frame edge belongs to the video, not to nearby text.
        f = _attribute(_page('<video id="v" class="clip" muted></video>'),
                       _doc({"v": "declared"}, {"v": 1}, {"v": (0, 0, 1920, 1080)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["classification"]) for x in f], [("INFO", "shape")])

    def test_painted_text_is_uncertain_not_error(self):
        f = _attribute(_page('<p id="t" style="background:#faf9f5">نص</p>'),
                       _doc({"t": "animated"}, {"t": 1}, {"t": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["classification"]) for x in f], [("WARNING", "uncertain")])

    def test_text_and_shape_sharing_ink_is_uncertain(self):
        f = _attribute(_page('<p id="t">نص</p><div id="bar" style="background:#141413"></div>'),
                       _doc({"t": "animated", "bar": "animated"}, {"t": 1, "bar": 1},
                            {"t": (1850, 300, 60, 60), "bar": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["classification"]) for x in f], [("WARNING", "uncertain")])

    def test_wrapper_container_does_not_steal_ownership(self):
        f = _attribute(_page('<div id="w"><p id="t">نص</p></div>'),
                       _doc({"w": "animated", "t": "animated"}, {"w": 1, "t": 1},
                            {"w": (0, 0, 1920, 1080), "t": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual(f[0]["owners"], ["t"])
        self.assertEqual(f[0]["severity"], "ERROR")

    def test_unresolved_identity_is_uncertain(self):
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"ghost": "animated"}, {"ghost": 1}, {"ghost": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([x["severity"] for x in f], ["WARNING"])

    def test_clipped_at_frame_edge_is_flagged(self):
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"t": "animated"}, {"t": 1}, {"t": (1880, 300, 40, 60)}),
                       [(1880, 300, 1920, 360)])
        self.assertEqual(f[0]["code"], "text_clipped_at_frame_edge")
        self.assertEqual(f[0]["severity"], "ERROR")

    def test_no_trace_geometry_yields_warning_only(self):
        root, _s, styles = ts.parse_html(_page('<p id="t">نص</p>'))
        geo = ts.TraceGeometry(None, root)
        out = ts.frame_margin_findings(10, _frame([(1850, 300, 1900, 360)]), width=W, height=H, margin=MARGIN,
                                       geometry=geo, rules=[], scene="s1", fps=FPS)
        self.assertEqual([x["severity"] for x in out], ["WARNING"])


def _canvas_doc(items):
    """items: {id: (kind, (x, y, w, h), alpha, paint)} constant over time."""
    ci = {}
    for key, (kind, (x, y, w, h), a, paint) in items.items():
        ci[key] = {"kind": kind, "scene": None, "x": [[0, x]], "y": [[0, y]], "w": [[0, w]],
                   "h": [[0, h]], "alpha": [[0, a]], "paint": [[0, 1 if paint else 0]]}
    return {"fps": FPS, "elements": [], "tracks": {}, "boxes": {}, "canvas_items": ci}


class CanvasItemTests(unittest.TestCase):
    """Text drawn on a canvas by a style engine is attributed like DOM text."""
    PAGE = _page('<canvas id="c" width="1920" height="1080"></canvas>')

    def codes(self, items, rects):
        return [(x["severity"], x["code"], x["classification"], x["owners"])
                for x in _attribute(self.PAGE, _canvas_doc(items), rects)]

    def test_canvas_text_in_margin_is_error(self):
        self.assertEqual(self.codes({"note:1990": ("text", (1850, 300, 60, 60), 1, False)}, [(1850, 300, 1900, 360)]),
                         [("ERROR", "safe_margin", "text", ["canvas:note:1990"])])

    def test_invisible_canvas_text_is_not_an_owner(self):
        self.assertEqual(self.codes({"note": ("text", (1850, 300, 60, 60), 0, False)}, [(1850, 300, 1900, 360)]),
                         [("WARNING", "safe_margin_unattributed", "unattributed", [])])

    def test_declared_chrome_is_info(self):
        self.assertEqual(self.codes({"row:3": ("chrome", (1850, 300, 60, 60), 1, False)}, [(1850, 300, 1900, 360)]),
                         [("INFO", "safe_margin_chrome_excluded", "chrome", ["canvas:row:3"])])

    def test_canvas_shape_is_info(self):
        self.assertEqual(self.codes({"line:2000": ("shape", (1850, 300, 60, 60), 1, False)}, [(1850, 300, 1900, 360)])[0][:3],
                         ("INFO", "safe_margin_shape_excluded", "shape"))

    def test_text_sharing_ink_with_chrome_is_uncertain(self):
        f = self.codes({"cell:A1": ("text", (1850, 300, 60, 60), 1, False),
                        "row:1": ("chrome", (1850, 300, 60, 60), 1, False)}, [(1850, 300, 1900, 360)])
        self.assertEqual(f[0][:3], ("WARNING", "safe_margin_uncertain", "uncertain"))

    def test_painted_canvas_text_is_uncertain(self):
        f = self.codes({"cell:B9": ("text", (1850, 300, 60, 60), 1, True)}, [(1850, 300, 1900, 360)])
        self.assertEqual(f[0][:3], ("WARNING", "safe_margin_uncertain", "uncertain"))

    def test_canvas_items_count_as_trace_geometry(self):
        root, _s, _st = ts.parse_html(self.PAGE)
        geo = ts.TraceGeometry(_canvas_doc({"t": ("text", (0, 0, 10, 10), 1, False)}), root)
        self.assertTrue(geo.available)
        self.assertEqual(geo.canvas_count(), 1)
        self.assertEqual(geo.state("canvas:t", 5), (1, (0, 0, 10, 10)))


class IdentityTests(unittest.TestCase):
    def test_path_key_resolves_to_indexed_descendant(self):
        html = _page('<div id="s3wrap"><p class="cb">a</p><p id="cnt" class="cb">b</p><p class="cb">c</p></div>')
        root, _s, _st = ts.parse_html(html)
        self.assertEqual(ts.resolve_element(root, "s3wrap>p.cb:0").children, ["a"])
        self.assertEqual(ts.resolve_element(root, "s3wrap>p.cb:2").children, ["c"])
        self.assertEqual(ts.resolve_element(root, "cnt").children, ["b"])
        self.assertIsNone(ts.resolve_element(root, "s3wrap>p.cb:9"))

    def test_duplicate_trace_keys_are_unresolved(self):
        root, _s, _st = ts.parse_html(_page('<p id="t">x</p>'))
        self.assertIsNone(ts.resolve_element(root, "t~2"))


class DuplicateKeyTests(unittest.TestCase):
    """Duplicate trace keys (~N suffix) represent different DOM elements with the
    same base key. Without the trace's insertion-order mapping we cannot resolve
    them unambiguously, so they must escalate to ERROR rather than pass as a
    WARNING."""

    def test_duplicate_text_key_overflow_is_blocking_error(self):
        # Two distinct <p id="t"> elements; the trace deduplicates the second as "t~2".
        # Even though the element contains Arabic text, we cannot safely resolve the
        # duplicate key, so the margin violation must not downgrade to WARNING.
        html = _page('<p id="t">نص</p><p id="t">نص آخر</p>')
        doc = _doc({"t": "animated", "t~2": "animated"}, {"t": 1, "t~2": 1},
                   {"t": (20, 300, 60, 60), "t~2": (1850, 300, 60, 60)})
        f = _attribute(html, doc, [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"], x["owners"]) for x in f],
                         [("ERROR", "safe_margin_unresolved_duplicate", "unresolved_duplicate", ["t~2"])])

    def test_duplicate_shape_key_is_blocking_error_when_unresolved(self):
        # Non-text element with a duplicate trace key. Because identity cannot be
        # established, we must treat it as a potential text violation (ERROR) rather
        # than assume it is a non-text shape.
        html = _page('<div id="bar" style="background:#141413"></div><div id="bar" style="background:#141413"></div>')
        doc = _doc({"bar": "animated", "bar~2": "animated"}, {"bar": 1, "bar~2": 1},
                   {"bar": (20, 300, 60, 60), "bar~2": (1850, 300, 60, 60)})
        f = _attribute(html, doc, [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"]) for x in f],
                         [("ERROR", "safe_margin_unresolved_duplicate", "unresolved_duplicate")])

    def test_ambiguous_duplicate_key_is_blocking_error(self):
        # t~2 appears in the trace, but the DOM only contains one element with id t.
        # The duplicate cannot be resolved, so the violation must be an ERROR.
        html = _page('<p id="t">نص</p>')
        doc = _doc({"t": "animated", "t~2": "animated"}, {"t": 1, "t~2": 1},
                   {"t": (20, 300, 60, 60), "t~2": (1850, 300, 60, 60)})
        f = _attribute(html, doc, [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"], x["owners"]) for x in f],
                         [("ERROR", "safe_margin_unresolved_duplicate", "unresolved_duplicate", ["t~2"])])

    def test_repeated_base_key_without_suffix_still_resolves_as_text(self):
        # A single text element with a plain key should still be classified normally.
        f = _attribute(_page('<p id="t">نص</p>'),
                       _doc({"t": "animated"}, {"t": 1}, {"t": (1850, 300, 60, 60)}),
                       [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"], x["owners"]) for x in f],
                         [("ERROR", "safe_margin", "text", ["t"])])

    def test_tilde_in_non_duplicate_key_is_uncertain_warning(self):
        # Keys that contain '~' but do not match the hf_trace.mjs dedup pattern
        # (base~N, N >= 2) should follow the normal unresolved path (WARNING).
        html = _page('<p id="my~key">نص</p>')
        doc = _doc({"my~key": "animated"}, {"my~key": 1}, {"my~key": (1850, 300, 60, 60)})
        f = _attribute(html, doc, [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"], x["owners"]) for x in f],
                         [("WARNING", "safe_margin_uncertain", "uncertain", ["my~key"])])

    def test_duplicate_suffix_less_than_two_is_uncertain_warning(self):
        # A suffix of ~1 is not a valid hf_trace.mjs dedup suffix, so it must
        # not be treated as an duplicate trace key.
        html = _page('<p id="t">نص</p><p id="t~1">نص آخر</p>')
        doc = _doc({"t": "animated", "t~1": "animated"}, {"t": 1, "t~1": 1},
                   {"t": (20, 300, 60, 60), "t~1": (1850, 300, 60, 60)})
        f = _attribute(html, doc, [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"], x["owners"]) for x in f],
                         [("WARNING", "safe_margin_uncertain", "uncertain", ["t~1"])])

    def test_duplicate_without_base_key_is_uncertain_warning(self):
        # t~2 without a corresponding base key 't' is not a true duplicate trace
        # key; it remains an generic unresolved key and a WARNING.
        html = _page('<p id="t~2">نص</p>')
        doc = _doc({"t~2": "animated"}, {"t~2": 1}, {"t~2": (1850, 300, 60, 60)})
        f = _attribute(html, doc, [(1850, 300, 1900, 360)])
        self.assertEqual([(x["severity"], x["code"], x["classification"], x["owners"]) for x in f],
                         [("WARNING", "safe_margin_uncertain", "uncertain", ["t~2"])])


class FrameMappingTests(unittest.TestCase):
    def test_scene_start_frame_and_neighbours_are_sampled(self):
        scenes = [{"id": "s3", "start": 204, "end": 426}]
        frames = ts.sample_frames(870, FPS, scenes)
        for f in (203, 204, 205, 425, 426, 427):
            self.assertIn(f, frames)

    def test_half_second_cadence_includes_known_frame(self):
        self.assertIn(720, ts.sample_frames(870, FPS, []))   # 24.0 s

    def test_timestamp_is_frame_over_fps(self):
        self.assertEqual(round(6.8 * FPS), 204)
        self.assertEqual(204 / FPS, 6.8)
        out = _attribute(_page('<p id="t">نص</p>'),
                         _doc({"t": "animated"}, {"t": 1}, {"t": (1850, 300, 60, 60)}),
                         [(1850, 300, 1900, 360)], idx=204)
        self.assertEqual((out[0]["frame"], out[0]["time"]), (204, 6.8))


class NoAnnotationSuppressionTests(unittest.TestCase):
    def test_qa_entry_point_takes_no_annotations(self):
        import inspect
        params = inspect.signature(ts.post_render_findings).parameters
        self.assertFalse({"spec", "discontinuities", "annotations"} & set(params))
        with open(ts.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("discontinuit", src)
        self.assertNotIn("resolve_annotations", src)


if __name__ == "__main__":
    unittest.main()
