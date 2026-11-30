"""Style registry and checker for Motion Studio visual styles (styles/<slug>/).

stdlib only. Reads files; never writes them (except `init`, which copies a starter).

A style is a fixed engine plus a story JSON embedded in the project's index.html
(<script type="application/json" id="ms-style-story">). The checker proves what a
render cannot: that every number on screen follows from its inputs or its data,
that text stays readable on a phone, and that the hook is on screen at frame 0.
"""

from __future__ import annotations

import ast
import json
import math
import os
import re
import shutil
from typing import Dict, List, Optional, Tuple

STYLES_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(STYLES_DIR)
TEMPLATE_FONTS = os.path.join(ROOT, "templates", "tech-news-ar", "assets", "fonts")
CANVAS_TEXT = os.path.join(STYLES_DIR, "lib", "canvas-text.js")
ALEXANDRIA = ("Alexandria-arabic.woff2", "Alexandria-latin.woff2", "OFL-Alexandria.txt")
STORY_RE = re.compile(r'<script type="application/json" id="ms-style-story">(.*?)</script>', re.S)
TASHKEEL = re.compile("[ً-ْٰ]")
PLACEHOLDER = re.compile(r"\{(v1?|d):(\d{4})(?::(\d{4}))?\}")
TYPED_PERCENT = re.compile(r"\d+(?:\.\d+)?\s*%|%\s*\d")
STYLE_SECTIONS = ("## 1. Essence", "## 2. Materials", "## 3. Colour", "## 4. Type and captions",
                  "## 5. Motion", "## 6. Camera", "## 7. Sound", "## 8. Native moves",
                  "## 9. Pitfalls", "## 10. Story", "## 11. Checks")
STYLE_FIELDS = ("slug", "name_ar", "name_en", "engine", "global", "starter", "formats", "uses",
                "needs", "floor_px", "hook_max_s")
SOURCE_FIELDS = ("publisher", "indicator", "title", "url", "licence", "retrieved")
SHEET_DEFAULT_COLUMNS = 12
SHEET_DEFAULT_ROWS = 60


class Report:
    def __init__(self) -> None:
        self.items: List[Dict] = []

    def error(self, code: str, msg: str) -> None:
        self.items.append({"level": "ERROR", "code": code, "message": msg})

    def warn(self, code: str, msg: str) -> None:
        self.items.append({"level": "WARN", "code": code, "message": msg})

    @property
    def errors(self) -> List[Dict]:
        return [i for i in self.items if i["level"] == "ERROR"]

    def codes(self) -> List[str]:
        return [i["code"] for i in self.items]


# ---------------------------------------------------------------- registry

def registry() -> Dict[str, Dict]:
    out = {}
    for name in sorted(os.listdir(STYLES_DIR)):
        path = os.path.join(STYLES_DIR, name, "style.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
            meta["dir"] = os.path.dirname(path)
            out[meta.get("slug", name)] = meta
    return out


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def load_story(project_dir: str) -> Tuple[Optional[Dict], str]:
    html_path = os.path.join(project_dir, "index.html")
    html = _read(html_path)
    m = STORY_RE.search(html)
    if not m:
        return None, html
    return json.loads(m.group(1)), html


# ---------------------------------------------------------------- shared maths (mirror the engines)

def _ease(u: float) -> float:
    return 0.0 if u <= 0 else 1.0 if u >= 1 else u * u * (3 - 2 * u)


def zoom_at(keys: List[List[float]], t: float) -> float:
    """Camera zoom at t: smoothstep between keys, interpolated in 1/zoom (as the engines do)."""
    i = 0
    while i < len(keys) - 2 and t > keys[i + 1][0]:
        i += 1
    t0, z0 = keys[i][0], keys[i][3]
    t1, z1 = keys[min(i + 1, len(keys) - 1)][0], keys[min(i + 1, len(keys) - 1)][3]
    u = _ease((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
    return 1.0 / ((1 / z0) + ((1 / z1) - (1 / z0)) * u)


def js_round(x: float) -> int:
    """Math.round in JavaScript (half rounds up), not Python's banker's rounding."""
    return int(math.floor(x + 0.5))


def fill_placeholders(text: str, values: Dict[int, float]) -> str:
    def rep(m: re.Match) -> str:
        kind, a, b = m.group(1), int(m.group(2)), m.group(3)
        if kind == "d":
            return str(js_round(values[int(b)] - values[a]))
        return ("%.1f" % values[a]) if kind == "v1" else str(js_round(values[a]))
    return PLACEHOLDER.sub(rep, text)


# ---------------------------------------------------------------- spreadsheet arithmetic

_REF = re.compile(r"\b([A-Z])(\d+)\b")
_SUM = re.compile(r"SUM\(([A-Z]\d+):([A-Z]\d+)\)")


def _cells_in(a: str, b: str) -> List[str]:
    ca, ra = a[0], int(a[1:])
    cb, rb = b[0], int(b[1:])
    return ["%s%d" % (chr(c), r) for c in range(min(ord(ca), ord(cb)), max(ord(ca), ord(cb)) + 1)
            for r in range(min(ra, rb), max(ra, rb) + 1)]


def _safe_eval(expr: str) -> float:
    node = ast.parse(expr, mode="eval")
    for n in ast.walk(node):
        if not isinstance(n, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub,
                              ast.Mult, ast.Div, ast.USub, ast.UAdd)):
            raise ValueError("unsupported token in formula")
    return float(eval(compile(node, "<formula>", "eval"), {"__builtins__": {}}, {}))


def evaluate_formula(formula: str, values: Dict[str, float]) -> float:
    body = formula.lstrip("=")

    def sum_rep(m: re.Match) -> str:
        cells = _cells_in(m.group(1), m.group(2))
        missing = [c for c in cells if c not in values]
        if missing:
            raise KeyError(missing[0])
        return repr(sum(values[c] for c in cells))
    body = _SUM.sub(sum_rep, body)

    def ref_rep(m: re.Match) -> str:
        key = m.group(0)
        if key not in values:
            raise KeyError(key)
        return repr(values[key])
    body = _REF.sub(ref_rep, body)
    return _safe_eval(body)


def _parse_number(text: str) -> Optional[float]:
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def shown_matches(value: float, shown: str) -> bool:
    s = shown.strip()
    if s.endswith("%"):
        num = _parse_number(s[:-1])
        if num is None:
            return False
        decimals = len(s[:-1].split(".")[1]) if "." in s[:-1] else 0
        return abs(value * 100 - num) <= 0.5 * 10 ** (-decimals) + 1e-9
    num = _parse_number(s)
    if num is None:
        return False
    decimals = len(s.split(".")[1]) if "." in s else 0
    return abs(value - num) <= 0.5 * 10 ** (-decimals) + 1e-9


def _cell_ok(ref: str, ncols: int, nrows: int) -> bool:
    m = re.fullmatch(r"([A-Z])(\d+)", ref)
    return bool(m) and ord(m.group(1)) - 65 < ncols and 1 <= int(m.group(2)) <= nrows


def check_spreadsheet(story: Dict, style: Dict, rep: Report) -> None:
    ncols = len(story.get("columns") or [0] * SHEET_DEFAULT_COLUMNS)
    nrows = story.get("rows", SHEET_DEFAULT_ROWS)
    cold = story.get("cold_open") or {}
    edits = story.get("edits") or []
    if not edits:
        rep.error("sheet_no_edits", "story has no edits")
        return
    last_end = -1.0
    values: Dict[str, float] = {}
    cell_px = story.get("cell_px", style.get("cell_px", 30))
    floor = style.get("floor_px", 39)
    for e in sorted(edits, key=lambda e: e["t"]):
        ref = e.get("ref", "")
        if not _cell_ok(ref, ncols, nrows):
            rep.error("sheet_bad_ref", "%s: not a cell on this sheet" % ref)
            continue
        if e["t"] < cold.get("until", 0):
            rep.error("sheet_edit_in_cold_open", "%s starts at %.2fs, inside the cold open" % (ref, e["t"]))
        if e["t"] < last_end - 1e-6:
            rep.error("sheet_edit_overlap", "%s starts at %.2fs before the previous edit ends" % (ref, e["t"]))
        if e.get("dur", 0) <= 0:
            rep.error("sheet_bad_duration", "%s: dur must be > 0" % ref)
        last_end = e["t"] + e.get("dur", 0)
        if TASHKEEL.search(e.get("input", "")):
            rep.error("tashkeel", "%s contains tashkeel" % ref)
        for rr, _col in e.get("refs", []):
            for part in rr.split(":"):
                if not _cell_ok(part, ncols, nrows):
                    rep.error("sheet_bad_ref", "%s: reference %s is off the sheet" % (ref, part))
        # readability of the cell while it is typed and when it lands
        for tt in (e["t"], e["t"] + e.get("dur", 0)):
            z = zoom_at(story["camera"], tt)
            if cell_px * z < floor - 1e-6:
                rep.error("sheet_unreadable", "%s at %.2fs: cell text %.1fpx < %dpx phone floor (zoom %.2f)"
                          % (ref, tt, cell_px * z, floor, z))
        # arithmetic: every number shown must follow from typed inputs
        inp = e.get("input", "")
        if inp.startswith("="):
            try:
                v = evaluate_formula(inp, values)
            except KeyError as k:
                rep.error("sheet_formula_ref", "%s: %s refers to %s, which has no number yet" % (ref, inp, k.args[0]))
                continue
            except (ValueError, SyntaxError, ZeroDivisionError) as err:
                rep.error("sheet_formula_invalid", "%s: %s (%s)" % (ref, inp, err))
                continue
            values[ref] = v
            if "shown" not in e:
                rep.error("sheet_formula_no_result", "%s: formula without a shown result" % ref)
            elif not shown_matches(v, e["shown"]):
                rep.error("sheet_arithmetic", "%s: %s = %s, but the sheet shows %s" % (ref, inp, _fmt(v), e["shown"]))
        else:
            num = _parse_number(inp)
            if num is not None:
                values[ref] = num
                if "shown" in e and not shown_matches(num, e["shown"]):
                    rep.error("sheet_arithmetic", "%s: typed %s, shown %s" % (ref, inp, e["shown"]))
    for r in story.get("rules", []):
        for c in r.get("cells", []):
            if not _cell_ok(c, ncols, nrows):
                rep.error("sheet_bad_ref", "rule cell %s is off the sheet" % c)
    pay = story.get("payoff")
    if pay and not _cell_ok(pay.get("from", ""), ncols, nrows):
        rep.error("sheet_bad_ref", "payoff.from %s is off the sheet" % pay.get("from"))
    ec = story.get("end_card")
    if ec:
        for part in ec.get("range", "").split(":"):
            if not _cell_ok(part, ncols, nrows):
                rep.error("sheet_bad_ref", "end_card range %s is off the sheet" % ec.get("range"))


def _fmt(v: float) -> str:
    return ("%.4f" % v).rstrip("0").rstrip(".")


# ---------------------------------------------------------------- data story

def _texts(story: Dict) -> List[Tuple[str, str]]:
    out = [("note@%s" % n.get("year"), n.get("text", "")) for n in story.get("notes", [])]
    out += [("caption@%.2f" % c[0], c[2]) for c in story.get("captions", [])]
    cold = story.get("cold_open") or {}
    if cold.get("caption"):
        out.append(("cold_open.caption", cold["caption"]))
    return out


def check_datastory(project_dir: str, story: Dict, style: Dict, rep: Report) -> None:
    src_rel, data_rel = story.get("source", "data/source.json"), story.get("data", "data/series.json")
    src_path, data_path = os.path.join(project_dir, src_rel), os.path.join(project_dir, data_rel)
    if not os.path.isfile(src_path):
        rep.error("data_no_source", "%s is missing: every data story needs its source and licence" % src_rel)
    else:
        try:
            src = json.loads(_read(src_path))
        except ValueError as err:
            rep.error("data_bad_source", "%s is not valid JSON (%s)" % (src_rel, err))
            src = {}
        for f in SOURCE_FIELDS:
            if not str(src.get(f, "")).strip():
                rep.error("data_source_field", "%s: missing %s" % (src_rel, f))
        lic = str(src.get("licence", "")).strip()
        if lic and lic not in story.get("source_line", ""):
            rep.error("data_source_line", "the on-screen source line must name the licence (%s)" % lic)
    series = story.get("series") or []
    if not os.path.isfile(data_path):
        rep.error("data_no_series", "%s is missing" % data_rel)
    else:
        try:
            if json.loads(_read(data_path)) != series:
                rep.error("data_series_mismatch", "story.series differs from %s: copy it unchanged" % data_rel)
        except ValueError as err:
            rep.error("data_bad_series", "%s is not valid JSON (%s)" % (data_rel, err))
    if not series:
        rep.error("data_empty", "story.series is empty")
        return
    values = {int(y): float(v) for y, v in series}
    years = sorted(values)
    ax = story.get("axis", {})
    y0, y1 = ax.get("y", [0, 0])
    if not (y0 <= min(values.values()) and max(values.values()) <= y1):
        rep.error("data_axis_range", "y axis %s does not contain every value" % ax.get("y"))
    if y0 != 0 and not story.get("y_nonzero_reason"):
        rep.error("data_axis_zero", "y axis does not start at zero; add y_nonzero_reason and say it on screen")
    # landings
    land: Dict[int, float] = {}
    for seg in story.get("marks", []):
        ys = [y for y in years if seg["from"] <= y <= seg["to"]]
        for i, y in enumerate(ys):
            land[y] = seg["at"][i] if "at" in seg else seg["start"] + i * seg.get("step", 0)
    for y in years:
        if y not in land:
            rep.error("data_mark_missing", "year %d has no landing time in marks" % y)
    # numbers in text come from the data
    for where, text in _texts(story):
        if TASHKEEL.search(text):
            rep.error("tashkeel", "%s contains tashkeel" % where)
        for m in PLACEHOLDER.finditer(text):
            for yy in (m.group(2), m.group(3)):
                if yy and int(yy) not in values:
                    rep.error("data_placeholder_year", "%s: %s refers to a year not in the series" % (where, m.group(0)))
        if TYPED_PERCENT.search(PLACEHOLDER.sub("", text)):
            rep.error("data_typed_number", "%s: a percentage is typed by hand; use {v:YEAR} or {d:Y1:Y2}" % where)
    # notes: after their mark, readable
    floor = style.get("floor_px", 39)
    note_px = story.get("note_px", style.get("note_px", 44))
    tick_px = story.get("tick_px", style.get("tick_px", 34))
    for n in story.get("notes", []):
        y = n.get("year")
        if y not in values:
            rep.error("data_note_year", "note pinned to %s, which is not in the series" % y)
            continue
        if n["t"] < land.get(y, 0):
            rep.error("data_note_early", "note on %d appears at %.2fs, before its mark lands (%.2fs)" % (y, n["t"], land[y]))
        z = zoom_at(story["camera"], n["t"] + 0.9)
        if note_px * z < floor - 1e-6:
            rep.error("data_unreadable", "note on %d: %.1fpx < %dpx phone floor (zoom %.2f)" % (y, note_px * z, floor, z))
    for key in story.get("camera", []):
        if tick_px * key[3] < floor - 1e-6:
            rep.error("data_unreadable", "camera key at %.2fs: tick labels %.1fpx < %dpx phone floor"
                      % (key[0], tick_px * key[3], floor))


# ---------------------------------------------------------------- project / style

def _same_bytes(a: str, b: str) -> bool:
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def check_project(project_dir: str) -> Report:
    rep = Report()
    if not os.path.isfile(os.path.join(project_dir, "index.html")):
        rep.error("no_index", "index.html is missing")
        return rep
    try:
        story, html = load_story(project_dir)
    except ValueError as err:
        rep.error("story_invalid", "story JSON does not parse (%s)" % err)
        return rep
    if story is None:
        rep.error("no_story", 'index.html has no <script type="application/json" id="ms-style-story">')
        return rep
    styles = registry()
    style = styles.get(story.get("style", ""))
    if not style:
        rep.error("unknown_style", "style %r is not in styles/" % story.get("style"))
        return rep
    # composition contract
    if re.search(r"<html[^>]*\bdir\s*=", html):
        rep.error("html_dir_attribute", 'remove dir from <html>: HyperFrames renders a blank video (RTL is handled by the engine)')
    if html.count('window.__timelines["main"] =') != 1:
        rep.error("timeline_registration", 'register window.__timelines["main"] exactly once')
    m = re.search(r'data-composition-id="main"[^>]*?data-duration="([\d.]+)"', html, re.S)
    if not m:
        rep.error("composition_root", 'missing data-composition-id="main" with data-duration')
    elif abs(float(m.group(1)) - float(story.get("duration", -1))) > 1e-6:
        rep.error("duration_mismatch", "root data-duration %s != story duration %s" % (m.group(1), story.get("duration")))
    engine_rel = style["engine"].replace("starter/", "", 1)
    if not _same_bytes(os.path.join(project_dir, engine_rel), os.path.join(style["dir"], style["engine"])):
        rep.error("engine_modified", "%s must be byte-identical to styles/%s/%s (change the story, not the engine)"
                  % (engine_rel, style["slug"], style["engine"]))
    # canvas text contract: margin-safe text, published to the production trace
    if not _same_bytes(os.path.join(project_dir, "lib", "canvas-text.js"), CANVAS_TEXT):
        rep.error("canvas_text_modified", "lib/canvas-text.js must be byte-identical to styles/lib/canvas-text.js")
    tags = re.findall(r'<script src="lib/([\w.-]+)"', html)
    engine_file = os.path.basename(style["engine"])
    if "canvas-text.js" not in tags or engine_file not in tags or tags.index("canvas-text.js") > tags.index(engine_file):
        rep.error("canvas_text_order", 'load <script src="lib/canvas-text.js"> before lib/%s' % engine_file)
    for f in ALEXANDRIA:
        if not _same_bytes(os.path.join(project_dir, "assets", "fonts", f), os.path.join(TEMPLATE_FONTS, f)):
            rep.error("fonts", "assets/fonts/%s must be the bundled Alexandria file" % f)
    # hook first
    dur = float(story.get("duration", 0))
    cold = story.get("cold_open")
    if not cold:
        rep.error("hook_missing", "no cold_open: the answer must be on screen at frame 0")
    else:
        if cold.get("until", 99) > style.get("hook_max_s", 3.0):
            rep.error("hook_late", "cold_open lasts %.2fs; the build must start by %.1fs" % (cold.get("until"), style["hook_max_s"]))
        if not (cold.get("until", 0) < cold.get("state_at", -1) <= dur):
            rep.error("hook_state", "cold_open.state_at must fall after the cold open and within the video")
        if not str(cold.get("caption", "")).strip():
            rep.error("hook_caption", "cold_open needs a hook caption")
    cam = story.get("camera") or []
    if not cam or any(cam[i][0] > cam[i + 1][0] for i in range(len(cam) - 1)):
        rep.error("camera_order", "camera keys must exist and be in time order")
        return rep
    for c in story.get("captions", []):
        if not (0 <= c[0] < c[1] <= dur + 1e-6):
            rep.error("caption_time", "caption %r has times outside the video" % c[2])
        if TASHKEEL.search(c[2]):
            rep.error("tashkeel", "caption %r contains tashkeel" % c[2])
    # handle follows the project's identity
    meta_path = os.path.join(project_dir, "meta.json")
    if os.path.isfile(meta_path):
        try:
            ident = (json.loads(_read(meta_path)).get("design_manifest") or {}).get("user_identity") or {}
        except ValueError:
            ident = {}
        handle = (story.get("end_card") or {}).get("handle", story.get("handle"))
        if ident.get("show_handle") is False and handle:
            rep.error("handle_hidden", "show_handle is false: remove the handle from the story")
        elif ident.get("x_handle") and handle and handle != ident["x_handle"]:
            rep.error("handle_mismatch", "story handle %s != user_identity.x_handle %s" % (handle, ident["x_handle"]))
    if style["slug"] == "spreadsheet-ar":
        check_spreadsheet(story, style, rep)
    elif style["slug"] == "datastory-ar":
        check_datastory(project_dir, story, style, rep)
    return rep


def check_style(slug: str) -> Report:
    styles = registry()
    rep = Report()
    style = styles.get(slug)
    if not style:
        rep.error("unknown_style", "no styles/%s/style.json" % slug)
        return rep
    for f in STYLE_FIELDS:
        if f not in style:
            rep.error("style_field", "style.json: missing %s" % f)
    doc = os.path.join(style["dir"], "STYLE.md")
    if not os.path.isfile(doc):
        rep.error("style_doc", "STYLE.md is missing")
    else:
        text = _read(doc)
        for s in STYLE_SECTIONS:
            if s not in text:
                rep.error("style_doc_section", "STYLE.md: missing section %r" % s)
    starter = os.path.join(style["dir"], style.get("starter", "starter"))
    for item in check_project(starter).items:
        rep.items.append(dict(item, message="starter: " + item["message"]))
    return rep


def init_project(slug: str, dest: str) -> str:
    style = registry().get(slug)
    if not style:
        raise KeyError(slug)
    if os.path.exists(dest) and os.listdir(dest):
        raise FileExistsError(dest)
    shutil.copytree(os.path.join(style["dir"], style.get("starter", "starter")), dest, dirs_exist_ok=True)
    return dest
