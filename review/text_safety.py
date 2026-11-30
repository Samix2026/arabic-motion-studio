"""Arabic text safety: static source scan, rendered-frame margin measurement and
element attribution (stdlib + review.process/pixels only; read-only).

Moved from design/text_safety.py. design/text_safety.py re-exports these names
as a backward-compatible wrapper.

Three layers:
1. Static source scan (index.html + inline scripts): text clip reveals and
   concealment CSS on text (ERROR); mixed Arabic/Latin text without bidi
   isolation (WARNING).
2. Legacy frame-bounds check (`frame_findings`): whole-frame ink bounds vs the
   safe margin. Kept for the design checker; it cannot tell text from shapes.
3. Post-render attribution (`post_render_findings`): ink outside the safe margin
   is clustered and attributed to visible traced elements by pixel overlap with
   the trace boxes. ERROR only when every owner is text without its own paint.
   Anything uncertain is WARNING with evidence. Annotations are never read here.
   Text drawn on a canvas by a style engine is attributed the same way: the
   engine publishes each item it drew (styles/lib/canvas-text.js) and the trace
   carries them as `canvas_items` (kind text / chrome / shape).

Safe margin: 100 px per side at 1920 px width (scaled). The design checker uses
dark ink (luma < 130) outside the chrome bands. Post-render QA uses a safe zone
(`resolve_safe_zone`): landscape keeps the same margin and chrome bands but picks
the ink polarity from each frame's background (so a dark field is not itself
mistaken for text); portrait scans the full frame between its chrome bands with
the same automatic polarity; a `social-short` project uses its platforms'
configured safe zones.
"""

from __future__ import annotations

import bisect
import html.parser
import json
import os
import re
import subprocess
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import process, pixels

ERROR, WARNING, INFO = "ERROR", "WARNING", "INFO"
CANVAS_PREFIX = "canvas:"   # trace keys of canvas items (styles/lib/canvas-text.js)
CHROME_TOP, CHROME_BOTTOM = 110, 990   # chrome/credit bands (ignored), landscape 1080
PORTRAIT_CHROME = (200, 320)           # portrait exempt bands (top, bottom): lib/type-scale.json text_safe
INK_LUMA = 130                         # text ink ~20, accent ~115; clay spark ~145 excluded
DEFAULT_MARGIN_PX_1920 = 100
SOCIAL_PROFILE = "social-short"
_DARK_INK = re.compile(rb"[\x00-\x81]+")   # luma < INK_LUMA: dark text on a light field
_LIGHT_INK = re.compile(rb"[\x82-\xff]+")  # luma >= INK_LUMA: light text on a dark field
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CONCEALING = ("clip-path", "mask", "mask-image", "-webkit-mask", "-webkit-mask-image",
              "text-overflow", "-webkit-line-clamp", "line-clamp")
OVERFLOW_PROPS = ("overflow", "overflow-x", "overflow-y")
ARABIC = re.compile(r"[\u0600-\u06FF]")
LATIN = re.compile(r"[A-Za-z]")
EDGE_PAD = 40                          # crop padding (px) around a finding
TEXT_OVERHANG_PAD = 16                 # glyph overhang (ascent/descent) beyond a text line box
_PATH_KEY = re.compile(r"^([A-Za-z][\w-]*)>([A-Za-z][\w-]*)\.([\w-]+):(\d+)$")
_DUPLICATE_KEY = re.compile(r"^(.+)~(\d+)$")


# ---------------------------------------------------------------- HTML model

class Node:
    def __init__(self, tag: str, attrs: Dict[str, str], parent: "Optional[Node]"):
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: List = []   # Node or str

    @property
    def id(self) -> str:
        return self.attrs.get("id", "")

    @property
    def classes(self) -> List[str]:
        return self.attrs.get("class", "").split()

    def has_text(self) -> bool:
        for c in self.children:
            if isinstance(c, str):
                if c.strip():
                    return True
            elif c.tag not in ("script", "style") and c.has_text():
                return True
        return False

    def direct_text(self) -> bool:
        """Text owned by this element itself (not only by descendants)."""
        return any(isinstance(c, str) and c.strip() for c in self.children)

    def element_children(self) -> List["Node"]:
        return [c for c in self.children if isinstance(c, Node)]

    def walk(self) -> Iterable["Node"]:
        for c in self.children:
            if isinstance(c, Node):
                yield c
                yield from c.walk()


class _Builder(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", {}, None)
        self.stack = [self.root]
        self.scripts: List[str] = []
        self.styles: List[str] = []
        self._raw: Optional[str] = None
        self._buf: List[str] = []

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag in ("script", "style"):
            self._raw, self._buf = tag, []
            self.stack.append(node)
            return
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        if self._raw == tag:
            (self.scripts if tag == "script" else self.styles).append("".join(self._buf))
            self._raw = None
            self.stack.pop()
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self._raw:
            self._buf.append(data)
        else:
            self.stack[-1].children.append(data)


def parse_html(src: str):
    b = _Builder()
    b.feed(src)
    return b.root, b.scripts, b.styles


def _css_rules(css: str) -> List:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = []
    for sel_text, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if "@" in sel_text:
            continue
        decls = {}
        for d in body.split(";"):
            if ":" in d:
                p, v = d.split(":", 1)
                decls[p.strip().lower()] = v.strip().lower()
        for sel in sel_text.split(","):
            rules.append((sel.strip(), decls))
    return rules


def _matches(node: Node, sel: str) -> bool:
    if sel.startswith("#"):
        return node.id == sel[1:]
    if sel.startswith("."):
        return sel[1:] in node.classes
    return node.tag == sel and sel.isidentifier()


def effective_styles(node: Node, rules: List) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for sel, decls in rules:
        if _matches(node, sel):
            out.update(decls)
    for d in node.attrs.get("style", "").split(";"):
        if ":" in d:
            p, v = d.split(":", 1)
            out[p.strip().lower()] = v.strip().lower()
    return out


def _find_by_id(root: Node, ident: str) -> Optional[Node]:
    for n in root.walk():
        if n.id == ident:
            return n
    return None


def _targets(root: Node, selector: str) -> List[Node]:
    """Resolve `#id` or `#id .cls` (the forms used by the scene timelines)."""
    parts = selector.split()
    if not parts or not parts[0].startswith("#"):
        return []
    base = _find_by_id(root, parts[0][1:])
    if base is None:
        return []
    if len(parts) == 1:
        return [base]
    cls = parts[1].lstrip(".")
    return [n for n in base.walk() if cls in n.classes]


_BORDER_PAINT = re.compile(r"^border(-(top|right|bottom|left))?(-width|-style)?$")


def _has_paint(node: Node, rules: List) -> bool:
    """True when the element draws its own background colour/gradient/image or a visible border."""
    st = effective_styles(node, rules)
    bg = " ".join(st.get(p, "") for p in ("background", "background-color", "background-image"))
    if re.search(r"#[0-9a-f]{3,8}|rgba?\(|gradient|url\(", bg):
        return True
    for p, v in st.items():
        if _BORDER_PAINT.match(p) and v and not re.match(r"^(none|hidden|0(px)?)(\s|$)", v):
            return True
    return False


_INSET = re.compile(r"^\s*inset\(([^)]*)\)\s*$")


def _clip_state(value: str) -> str:
    """'open' (nothing clipped), 'closed' (everything clipped) or 'partial' for a clip-path value."""
    v = value.strip().lower()
    if v in ("none", "", "unset", "initial"):
        return "open"
    m = _INSET.match(v)
    if not m:
        return "partial"
    parts = [p for p in re.split(r"\s+", m.group(1).split("round")[0].strip()) if p]
    nums = []
    for p in parts:
        n = re.match(r"^(-?[0-9.]+)(%|px)?$", p)
        if not n:
            return "partial"
        nums.append((float(n.group(1)), n.group(2) or "px"))
    if all(x == 0 for x, _ in nums):
        return "open"
    # CSS shorthand: 1 value = all sides; 2 = t/b, r/l; 3 = t, r/l, b; 4 = t, r, b, l
    t, r, b, l = {1: lambda n: (n[0], n[0], n[0], n[0]), 2: lambda n: (n[0], n[1], n[0], n[1]),
                  3: lambda n: (n[0], n[1], n[2], n[1]), 4: lambda n: tuple(n)}.get(
                      len(nums), lambda n: (n[0], n[1], n[2], n[3]))(nums)

    def pct(side):
        return side[0] if side[1] == "%" else 0.0
    if pct(t) + pct(b) >= 100 or pct(l) + pct(r) >= 100:
        return "closed"
    return "partial"


def static_findings(project_dir: str, html_path: Optional[str] = None) -> List[Dict]:
    path = html_path or os.path.join(project_dir, "index.html")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    root, scripts, styles = parse_html(src)
    rules = _css_rules("\n".join(styles))
    findings: List[Dict] = []

    seen = set()

    def add(code, sev, where, detail):
        key = (code, where, detail)
        if key in seen:
            return
        seen.add(key)
        findings.append({"code": code, "severity": sev, "where": where, "detail": detail})

    # 1. text clip reveals (JS timeline)
    # A reveal is transient when the text starts fully hidden and ends fully visible (or, for an
    # exit, starts fully visible and ends hidden): no frame shows a cut word as a resting state, so
    # it is a WARNING. It is an ERROR when part of the text rests visible while the rest is cut:
    # a reveal that starts partly open (MS `start` > 0, or a clip-path "from" that is neither fully
    # open nor fully closed) shows that cut state as a still, from the first frame of the scene,
    # which is the cover/thumbnail for a hook. A clip-path tween that does not end fully open or
    # fully closed leaves the text cut after the motion; that is an ERROR too.
    js = "\n".join(scripts)
    ms_call = re.compile(r"MS\.(enter\.maskReveal|exit\.maskOut)\(\s*tl\s*,\s*[\"']([^\"']+)[\"']\s*,"
                         r"\s*([^,)]+)\s*(?:,\s*(\{[^}]*\}))?\s*\)")
    for m in ms_call.finditer(js):
        kind, sel, opts = m.group(1), m.group(2), m.group(4) or ""
        sm = re.search(r"\bstart\s*:\s*([0-9.]+)", opts)
        start = float(sm.group(1)) if sm else 0.0
        for el in _targets(root, sel):
            if not el.has_text():
                continue
            where = "#" + el.id if el.id else sel
            if kind == "enter.maskReveal" and 0 < start < 1:
                add("text_clip_reveal", ERROR, where,
                    "MS mask reveal with start %.2f: the text rests %d%% revealed (cut words) from the scene's "
                    "first frame until the wipe runs; use MS.enter.wordReveal (whole words), or start fully hidden"
                    % (start, round(start * 100)))
            else:
                add("text_clip_transient", WARNING, where,
                    "MS %s on text: transient wipe (%s); no frame rests on cut text"
                    % ("mask reveal" if kind == "enter.maskReveal" else "mask out",
                       "fully hidden to fully visible" if kind == "enter.maskReveal" else "fully visible to hidden"))
    clip_tween = re.compile(r"tl\.(fromTo|to|from|set)\(\s*[\"']([^\"']+)[\"']([^;]*?)\)\s*;", re.S)
    for m in clip_tween.finditer(js):
        method, sel, body = m.group(1), m.group(2), m.group(3)
        insets = re.findall(r"clip(?:Path|-path)\s*:\s*[\"']([^\"']*)[\"']", body)
        if not insets:
            continue
        targets = [el for el in _targets(root, sel) if el.has_text()]
        if not targets:
            continue
        states = [_clip_state(v) for v in insets]
        if method == "fromTo" and len(states) >= 2:
            first, last = states[0], states[-1]
        elif method == "from":
            first, last = states[0], "open"
        else:  # to / set: the end state is what we know
            first, last = None, states[-1]
        transient = last in ("open", "closed") and first in (None, "open", "closed") and first != last
        if method in ("to", "set"):
            transient = last in ("open", "closed")
        for el in targets:
            where = "#" + el.id if el.id else sel
            if transient:
                add("text_clip_transient", WARNING, where,
                    "clip-path tween on text: transient (%s to %s)" % (first or "current", last))
            else:
                add("text_clip_reveal", ERROR, where,
                    "clip-path tween on text rests on a partial clip (%s to %s): part of the text stays cut"
                    % (first or "current", last))

    # 2. concealment CSS on text-bearing elements
    for n in root.walk():
        if n.tag in ("html", "body", "script", "style") or n.id == "root" or not n.has_text():
            continue
        st = effective_styles(n, rules)
        where = "#" + n.id if n.id else n.tag
        for p in CONCEALING:
            v = st.get(p)
            if v and v not in ("none", "initial", "unset"):
                add("text_concealment", ERROR, where, "%s: %s on text element (overflow must be fixed, not hidden)" % (p, v))
        for p in OVERFLOW_PROPS:
            v = st.get(p, "")
            if v.split()[0:1] and v.split()[0] in ("hidden", "clip"):
                add("text_concealment", ERROR, where, "%s: %s on text element (overflow must be fixed, not hidden)" % (p, v))

    # 3. mixed-script text without bidi isolation
    for n in root.walk():
        if n.tag in ("script", "style", "title", "head", "meta"):
            continue
        for c in n.children:
            if not isinstance(c, str) or not (ARABIC.search(c) and LATIN.search(c)):
                continue
            isolated, node = False, n
            while node is not None:
                if node.tag == "bdi" or node.attrs.get("dir", "").lower() == "ltr" \
                        or "lat" in node.classes or "num" in node.classes:
                    isolated = True
                    break
                node = node.parent
            if not isolated:
                add("bidi_reorder_risk", WARNING, "#" + n.id if n.id else n.tag,
                    "mixed Arabic/Latin text %r not isolated (wrap the Latin part in <bdi> or dir=ltr)" % c.strip()[:60])
    return findings


def _is_duplicate_trace_key(key: str, frame_state: Dict[str, Tuple]) -> bool:
    """True for hf_trace.mjs deduplication suffixes (base~N, N >= 2) whose
    base key is also present in this frame's trace state."""
    m = _DUPLICATE_KEY.match(key)
    if not m:
        return False
    base, n = m.group(1), int(m.group(2))
    return n >= 2 and base in frame_state


def resolve_element(root: Node, key: str) -> Optional[Node]:
    """Trace element key -> DOM node. `id` keys, or `scope>tag.cls:N` where N is
    the index among `tag.cls` descendants of the scope element (document order)."""
    if "~" in key:
        return None
    if re.fullmatch(r"[A-Za-z][\w-]*", key):
        return _find_by_id(root, key)
    m = _PATH_KEY.match(key)
    if not m:
        return None
    scope = _find_by_id(root, m.group(1))
    if scope is None:
        return None
    tag, cls, idx = m.group(2), m.group(3), int(m.group(4))
    matches = [n for n in scope.walk() if n.tag == tag and cls in n.classes]
    return matches[idx] if idx < len(matches) else None


# ---------------------------------------------------------------- legacy frame checks

def ink_bounds(gray: bytes, width: int, height: int, *, top: int = CHROME_TOP,
               bottom: int = CHROME_BOTTOM, threshold: int = INK_LUMA):
    """Bounding box (x0, x1, y0, y1) of text-like ink outside the chrome bands, or None."""
    x0, x1, y0, y1 = width, -1, height, -1
    for y in range(top, min(bottom, height)):
        row = gray[y * width:(y + 1) * width]
        xs = [x for x in range(width) if row[x] < threshold]
        if xs:
            x0, x1 = min(x0, xs[0]), max(x1, xs[-1])
            y0, y1 = min(y0, y), max(y1, y)
    return None if x1 < 0 else (x0, x1, y0, y1)


def margin_violations(bounds, width: int, margin: int) -> List[str]:
    if bounds is None:
        return []
    x0, x1, _, _ = bounds
    out = []
    if x0 < margin:
        out.append("left %dpx < %dpx" % (x0, margin))
    if x1 > width - margin:
        out.append("right %dpx < %dpx" % (width - x1, margin))
    return out


def scene_boundaries(project_dir: str) -> List[float]:
    with open(os.path.join(project_dir, "index.html"), encoding="utf-8") as fh:
        src = fh.read()
    starts = [float(x) for x in re.findall(r'data-start="([\d.]+)"', src)]
    ends = [float(s) + float(d) for s, d in re.findall(r'data-start="([\d.]+)"[^>]*data-duration="([\d.]+)"', src)]
    return sorted(set(starts + ends))


def frame_findings(video: str, duration: float, width: int, height: int, *,
                   step: float = 0.5, boundaries: Sequence[float] = (), margin: Optional[int] = None) -> List[Dict]:
    """Legacy whole-frame bounds check (time-sampled). Does not attribute ink."""
    margin = margin if margin is not None else round(DEFAULT_MARGIN_PX_1920 * width / 1920)
    times = sorted(set([round(i * step, 3) for i in range(int(duration / step) + 1)]
                       + [round(b + d, 3) for b in boundaries for d in (-1 / 30, 1 / 30)
                          if 0 <= b + d <= duration]))
    out: List[Dict] = []
    for t in (t for t in times if t < duration - 1 / 30 + 1e-6):
        buf = pixels.gray_frame(video, t, width, height)
        if buf is None:
            out.append({"code": "frame_unreadable", "severity": ERROR, "where": "t=%.2fs" % t,
                        "detail": "frame could not be decoded"})
            continue
        b = ink_bounds(buf, width, height)
        for v in margin_violations(b, width, margin):
            out.append({"code": "safe_margin", "severity": ERROR, "where": "t=%.2fs" % t,
                        "detail": "text ink %s (bounds x=%s..%s)" % (v, b[0], b[1])})
    return out


def check_project(project_dir: str, video: Optional[str] = None, *, step: float = 0.5,
                  frames: bool = True, duration: Optional[float] = None,
                  width: int = 1920, height: int = 1080) -> Dict:
    findings = static_findings(project_dir)
    if frames:
        video = video or os.path.join(project_dir, "renders", "video.mp4")
        if os.path.isfile(video):
            dur = duration or float(probe_duration(video) or 0)
            findings += frame_findings(video, dur, width, height, step=step,
                                       boundaries=scene_boundaries(project_dir))
        else:
            findings.append({"code": "no_video", "severity": WARNING, "where": video,
                             "detail": "no render; frame checks skipped"})
    errors = [f for f in findings if f["severity"] == ERROR]
    return {"project": project_dir, "pass": not errors, "errors": len(errors),
            "warnings": len(findings) - len(errors), "findings": findings,
            "not_covered": ["glyph-level clipping inside visible text", "multi-line wrap width",
                            "text vs shape collisions", "glyph overhang outside the text box"]}


def probe_duration(video: str) -> Optional[float]:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", video], capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


# ---------------------------------------------------------------- post-render attribution

def sample_frames(frames: int, fps: float, scenes: Sequence[Dict], step: float = 0.5) -> List[int]:
    """Established cadence: every `step` seconds, plus each scene start and end
    frame with one neighbour on either side (the boundary frames)."""
    out = set()
    k = 0
    while True:
        f = int(round(k * step * fps))
        if f >= frames:
            break
        out.add(f)
        k += 1
    for s in scenes:
        for edge in (s.get("start"), s.get("end")):
            if edge is None:
                continue
            for d in (-1, 0, 1):
                if 0 <= edge + d < frames:
                    out.add(edge + d)
    return sorted(out)


def scene_of(frame: int, scenes: Sequence[Dict]) -> Optional[str]:
    for s in scenes:
        if s.get("start") is not None and s["start"] <= frame < s.get("end", frame + 1):
            return s.get("id")
    return None


# ---------------------------------------------------------------- safe zones
#
# A zone is a dict: text ink must lie inside [left, width - right] x [top, height - bottom).
# Rows inside the exempt bands (exempt_top from the top, exempt_bottom from the bottom)
# are chrome and are not scanned. `ink` is "dark", "light" or "auto" (chosen per frame
# from the dominant background). `status` is "default", "provisional" or "verified";
# a provisional zone keeps text ERRORs blocking and labels them (zone_status: provisional).

def _legacy_zone(width: int, height: int, margin: int, top: int = CHROME_TOP,
                 bottom: int = CHROME_BOTTOM) -> Dict:
    return {"left": margin, "right": margin, "top": 0, "bottom": 0,
            "exempt_top": max(0, top), "exempt_bottom": max(0, height - bottom),
            "ink": "auto", "status": "default"}


def _zone_value(zone: Dict, key: str, fallback: Optional[str] = None) -> int:
    v = zone.get(key, zone.get(fallback, 0) if fallback else 0)
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError("safe_zone.%s must be a non-negative integer (got %r)" % (key, v))
    return v


def resolve_safe_zone(meta: Optional[Dict], width: int, height: int) -> Dict:
    """The text-safe zone for a render.

    Landscape: side margin 100 px at 1920 wide, chrome bands 110 / 990, ink polarity
    chosen per frame from the background. Portrait: the full frame between the
    portrait chrome bands, the same automatic polarity. A `social-short` project:
    the union (max per side) of every
    enabled platform's `outputs.platforms.<p>.safe_zone`, no chrome exemption, either
    polarity; provisional unless every zone is marked verified. Raises ValueError on
    malformed safe_zone values (user input)."""
    margin = round(DEFAULT_MARGIN_PX_1920 * width / 1920)
    if width >= height:
        return _legacy_zone(width, height, margin)
    scale = height / 1920.0
    zone = {"left": margin, "right": margin, "top": 0, "bottom": 0,
            "exempt_top": round(PORTRAIT_CHROME[0] * scale),
            "exempt_bottom": round(PORTRAIT_CHROME[1] * scale),
            "ink": "auto", "status": "default"}
    if not meta or meta.get("profile") != SOCIAL_PROFILE:
        return zone
    platforms = ((meta.get("outputs") or {}).get("platforms") or {})
    declared = [(name, p["safe_zone"]) for name, p in sorted(platforms.items())
                if isinstance(p, dict) and p.get("enabled") and isinstance(p.get("safe_zone"), dict)]
    if not declared:
        return zone
    for _name, z in declared:
        zone["left"] = max(zone["left"], _zone_value(z, "left", "side"))
        zone["right"] = max(zone["right"], _zone_value(z, "right", "side"))
        zone["top"] = max(zone["top"], _zone_value(z, "top"))
        zone["bottom"] = max(zone["bottom"], _zone_value(z, "bottom"))
    if zone["left"] + zone["right"] >= width or zone["top"] + zone["bottom"] >= height:
        raise ValueError("safe_zone leaves no visible area in %dx%d" % (width, height))
    zone.update(exempt_top=0, exempt_bottom=0, platforms=[n for n, _ in declared],
                status="verified" if all(z.get("status") == "verified" for _, z in declared)
                else "provisional")
    return zone


def frame_ink(buf: bytes, ink: str) -> str:
    """Concrete polarity for one frame: "auto" follows the dominant background luma."""
    if ink != "auto":
        return ink
    return "light" if pixels.frame_stats(buf[::16])["background_luma"] < 128 else "dark"


def zone_runs(buf: bytes, width: int, height: int, zone: Dict) -> List[Tuple[int, int, int]]:
    """Ink runs (y, x_start, x_end) outside the zone. `zone["ink"]` must be concrete.

    Rows above `top` / below `height - bottom` are scanned whole; other rows only in the
    side strips (x < left, x > width - right), so the cost is independent of the interior."""
    pat = _LIGHT_INK if zone["ink"] == "light" else _DARK_INK
    left, right, top = zone["left"], zone["right"], zone["top"]
    inner_bottom = height - zone["bottom"]
    right_start = width - right + 1
    runs: List[Tuple[int, int, int]] = []
    for y in range(max(0, zone["exempt_top"]), height - max(0, zone["exempt_bottom"])):
        row = buf[y * width:(y + 1) * width]
        if y < top or y >= inner_bottom:
            runs.extend((y, m.start(), m.end() - 1) for m in pat.finditer(row))
            continue
        for m in pat.finditer(row[:left]):
            runs.append((y, m.start(), m.end() - 1))
        for m in pat.finditer(row[right_start:]):
            runs.append((y, right_start + m.start(), right_start + m.end() - 1))
    return runs


def margin_runs(buf: bytes, width: int, height: int, margin: int,
                top: int = CHROME_TOP, bottom: int = CHROME_BOTTOM) -> List[Tuple[int, int, int]]:
    """Dark ink runs (y, x_start, x_end) outside the side margin between two chrome rows.

    Legacy entry point (landscape rule). Pixel rule matches margin_violations:
    left violation x < margin; right violation x > width - margin.
    """
    return zone_runs(buf, width, height, _legacy_zone(width, height, margin, top, bottom))


def cluster_runs(runs: Sequence[Tuple[int, int, int]]) -> List[List[Tuple[int, int, int]]]:
    """Group runs into clusters: runs in adjacent rows with overlapping x-ranges."""
    parent = list(range(len(runs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_row: Dict[int, List[int]] = {}
    for i, (y, _, _) in enumerate(runs):
        by_row.setdefault(y, []).append(i)
    for i, (y, a, b) in enumerate(runs):
        for j in by_row.get(y + 1, []):
            _, c, d = runs[j]
            if not (b < c or d < a):
                parent[find(i)] = find(j)
    groups: Dict[int, List[Tuple[int, int, int]]] = {}
    for i, r in enumerate(runs):
        groups.setdefault(find(i), []).append(r)
    return list(groups.values())


def bbox_of(cluster: Sequence[Tuple[int, int, int]]) -> Tuple[int, int, int, int]:
    return (min(a for _, a, _ in cluster), min(y for y, _, _ in cluster),
            max(b for _, _, b in cluster), max(y for y, _, _ in cluster))


def _run_hits_box(run: Tuple[int, int, int], box: Tuple[float, float, float, float]) -> bool:
    y, a, b = run
    x0, y0, x1, y1 = box
    return y0 <= y < y1 and not (b < x0 or a >= x1)


class TraceGeometry:
    """Per-element alpha and rendered box, read from a normalized trace document.

    Alpha comes from `tracks` (always kept). Boxes come from `boxes`, which
    normalization writes for every traced element (constant boxes included)."""

    def __init__(self, doc: Optional[Dict], root: Optional[Node]):
        self.kind: Dict[str, str] = {}
        self.nodes: Dict[str, Optional[Node]] = {}
        self._tracks: Dict[str, List] = {}
        self._boxes: Dict[str, Dict[str, List]] = {}
        self._canvas: Dict[str, Dict] = {}
        self.available = bool(doc and (doc.get("boxes") or doc.get("canvas_items")))
        if not doc:
            return
        for key, it in (doc.get("canvas_items") or {}).items():
            self._canvas[CANVAS_PREFIX + key] = it
        for e in doc.get("elements", []):
            self.kind[e["key"]] = e.get("reason", "")
            if e.get("reason") != "scene" and root is not None:
                self.nodes[e["key"]] = resolve_element(root, e["key"])
        self._tracks = doc.get("tracks", {})
        self._boxes = doc.get("boxes", {})

    @staticmethod
    def _at(kf: Optional[List], f: int) -> Optional[float]:
        if not kf:
            return None
        frames = [k[0] for k in kf]
        i = bisect.bisect_right(frames, f) - 1
        return kf[i][1] if i >= 0 else None

    def canvas_kind(self, key: str, f: int) -> Optional[Tuple[str, bool]]:
        """(kind, painted) for a canvas item, None for a DOM element."""
        it = self._canvas.get(key)
        if it is None:
            return None
        kind = it.get("kind")
        return (kind if kind in ("text", "chrome") else "shape"), bool(self._at(it.get("paint"), f))

    def state(self, key: str, f: int):
        """(alpha, box) at frame f; box is (x0, y0, x1, y1) or None."""
        it = self._canvas.get(key)
        if it is not None:
            vals = [self._at(it.get(p), f) for p in ("x", "y", "w", "h")]
            alpha = self._at(it.get("alpha"), f)
            if None in vals or vals[2] <= 0 or vals[3] <= 0:
                return alpha, None
            x, y, w, h = vals
            return alpha, (x, y, x + w, y + h)
        alpha = self._at(self._tracks.get(key + ".alpha"), f)
        b = self._boxes.get(key, {})
        vals = [self._at(b.get(p), f) for p in ("x", "y", "w", "h")]
        if None in vals or vals[2] <= 0 or vals[3] <= 0:
            return alpha, None
        x, y, w, h = vals
        return alpha, (x, y, x + w, y + h)

    def keys(self) -> List[str]:
        return [k for k, r in self.kind.items() if r != "scene"] + list(self._canvas)

    def canvas_count(self) -> int:
        return len(self._canvas)


def _classify_owner(node: Optional[Node], rules: List) -> Tuple[str, bool]:
    """('text'|'shape'|'container'|'unknown', painted). Painted text has its own background/border."""
    if node is None:
        return "unknown", False
    if node.direct_text():
        return "text", _has_paint(node, rules)
    if node.element_children():
        return "container", False
    if node.tag in ("img", "svg", "canvas", "video") or _has_paint(node, rules):
        return "shape", False
    return "container", False


def attribute_cluster(cluster, frame_state: Dict[str, Tuple], geometry: TraceGeometry,
                      rules: List, frame: int = 0) -> Dict:
    """Decide what the ink in one cluster belongs to. Pure given its inputs."""
    owners, text, shape, unknown, painted, duplicate_keys, chrome = [], [], [], [], [], [], []
    for key, (alpha, box) in frame_state.items():
        if box is None or alpha is None or alpha <= 0.01:
            continue                       # invisible or zero-size: never an owner
        kind, paint = geometry.canvas_kind(key, frame) or _classify_owner(geometry.nodes.get(key), rules)
        if kind == "container":
            continue                       # wrappers and scene roots own nothing by themselves
        pad = TEXT_OVERHANG_PAD if kind == "text" else 0
        hit_box = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)
        if not any(_run_hits_box(r, hit_box) for r in cluster):
            continue
        owners.append(key)
        if kind == "unknown":
            unknown.append(key)
            if _is_duplicate_trace_key(key, frame_state):
                duplicate_keys.append(key)
        elif kind == "text":
            text.append(key)
            if paint:
                painted.append(key)
        elif kind == "chrome":
            chrome.append(key)
        else:
            shape.append(key)
    if not owners:
        return {"class": "unattributed", "owners": [], "reason": "no visible traced element owns this ink"}
    if duplicate_keys:
        return {"class": "unresolved_duplicate", "owners": owners,
                "reason": "duplicate trace key could not be resolved: %s" % ", ".join(duplicate_keys)}
    if unknown:
        return {"class": "uncertain", "owners": owners, "reason": "owner identity unresolved: %s" % ", ".join(unknown)}
    if text and (shape or chrome):
        return {"class": "uncertain", "owners": owners,
                "reason": "text and non-text shapes both own the ink; glyph vs shape not separable"}
    if chrome and not shape:
        return {"class": "chrome", "owners": owners,
                "reason": "declared interface chrome of a simulated window owns the ink"}
    if chrome:
        return {"class": "shape", "owners": owners, "reason": "interface chrome and non-text shapes own the ink"}
    if shape:
        return {"class": "shape", "owners": owners, "reason": "non-text shape owns the ink"}
    if painted:
        return {"class": "uncertain", "owners": owners,
                "reason": "text element paints its own background/border: ink may be the box, not glyphs"}
    return {"class": "text", "owners": owners, "reason": "visible text without paint owns the ink"}


_SEVERITY = {"text": ERROR, "uncertain": WARNING, "unattributed": WARNING, "shape": INFO,
             "chrome": INFO, "unresolved_duplicate": ERROR}
_CODE = {"text": "safe_margin", "uncertain": "safe_margin_uncertain",
         "unattributed": "safe_margin_unattributed", "shape": "safe_margin_shape_excluded",
         "chrome": "safe_margin_chrome_excluded",
         "unresolved_duplicate": "safe_margin_unresolved_duplicate"}


def _side_of(bx: Tuple[int, int, int, int], zone: Dict, width: int) -> str:
    if bx[0] < zone["left"]:
        return "left"
    if bx[2] > width - zone["right"]:
        return "right"
    return "top" if bx[1] < zone["top"] else "bottom"


def frame_margin_findings(idx: int, buf: bytes, *, width: int, height: int, margin: int,
                          geometry: TraceGeometry, rules: List, scene: Optional[str], fps: float,
                          zone: Optional[Dict] = None) -> List[Dict]:
    """Findings for one frame. Without `zone` the legacy landscape rule applies (`margin`)."""
    zone = dict(zone) if zone else _legacy_zone(width, height, margin)
    zone["ink"] = frame_ink(buf, zone["ink"])
    runs = zone_runs(buf, width, height, zone)
    if not runs:
        return []
    keys = geometry.keys() if geometry.available else []
    state = {k: geometry.state(k, idx) for k in keys}
    groups: Dict[Tuple, Dict] = {}
    for cl in cluster_runs(runs):
        bx = bbox_of(cl)
        if geometry.available:
            verdict = attribute_cluster(cl, state, geometry, rules, idx)
        else:
            verdict = {"class": "unattributed", "owners": [],
                       "reason": "trace has no box geometry (refresh the trace)"}
        side = _side_of(bx, zone, width)
        edge = bx[0] <= 0 or bx[2] >= width - 1 or bx[1] <= 0 or bx[3] >= height - 1
        key = (verdict["class"], tuple(verdict["owners"]), side, edge)
        g = groups.setdefault(key, {"bbox": list(bx), "pixels": 0, "reason": verdict["reason"]})
        g["bbox"] = [min(g["bbox"][0], bx[0]), min(g["bbox"][1], bx[1]),
                     max(g["bbox"][2], bx[2]), max(g["bbox"][3], bx[3])]
        g["pixels"] += sum(b - a + 1 for _, a, b in cl)
    out = []
    for (klass, owners, side, edge), g in groups.items():
        code = _CODE[klass]
        if klass == "text" and edge:
            code = "text_clipped_at_frame_edge"
        finding = {"severity": _SEVERITY[klass], "code": code, "frame": idx,
                   "time": round(idx / fps, 3), "scene": scene, "side": side, "bbox": g["bbox"],
                   "pixels": g["pixels"], "owners": list(owners), "classification": klass,
                   "reason": g["reason"], "edge": edge}
        if zone["status"] != "default":
            finding["zone_status"] = zone["status"]
            if zone["status"] == "provisional":
                finding["reason"] += " (provisional platform safe zone: unverified values)"
        out.append(finding)
    return out


def iter_gray_frames(video: str, indices: Sequence[int], width: int, height: int):
    """Yield (frame_index, full-resolution gray bytes) for the requested frames, in
    order, from streaming ffmpeg decodes. Uses the same ffmpeg binary and env
    policy as review.process. Frames are decoded in bounded chunks because ffmpeg
    caps the size of a single ``select`` expression (a long OR chain of eq(n,i)
    terms fails to parse), which otherwise breaks on long videos."""
    from review.process import ensure_local, which_ffmpeg, _child_env
    abspath = ensure_local(video)
    if not indices:
        return
    size = width * height
    ordered = sorted(indices)
    for start in range(0, len(ordered), 32):
        chunk = ordered[start:start + 32]
        sel = "+".join("eq(n\\,%d)" % i for i in chunk)
        argv = [which_ffmpeg(), "-v", "error", "-i", abspath, "-map", "0:v:0", "-an",
                "-vf", "select='%s',format=gray" % sel, "-fps_mode", "passthrough",
                "-f", "rawvideo", "-"]
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=_child_env(os.path.dirname(abspath)),
                                cwd=os.path.dirname(abspath))
        try:
            for idx in chunk:
                buf = proc.stdout.read(size)
                if len(buf) != size:
                    return
                yield idx, buf
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=60)
            proc.stderr.close()


def write_still(video: str, frame: int, fps: float, out_path: str, crop: Optional[Tuple[int, int, int, int]] = None) -> bool:
    """Write one full-resolution PNG of `frame` (exact frame via -ss, first frame at or after idx/fps)."""
    from review.process import ensure_local, which_ffmpeg, _run_bounded
    abspath = ensure_local(video)
    out_path = os.path.abspath(out_path)
    vf = []
    if crop:
        x0, y0, x1, y1 = crop
        vf = ["-vf", "crop=%d:%d:%d:%d" % (x1 - x0, y1 - y0, x0, y0)]
    argv = [which_ffmpeg(), "-v", "error", "-ss", "%.3f" % (frame / fps), "-i", abspath,
            "-frames:v", "1"] + vf + ["-y", out_path]
    try:
        rc, _out, _err = _run_bounded(argv, timeout=60, cwd=os.path.dirname(out_path),
                                      max_stdout=1 << 16, max_stderr=64 << 10)
    except process.ProcessError:
        return False
    return rc == 0 and os.path.isfile(out_path)


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-")[:60] or "element"


def post_render_findings(project: str, video: str, *, fps: float, width: int, height: int, frames: int,
                         scenes: Sequence[Dict], trace_doc: Optional[Dict], out_dir: str,
                         step: float = 0.5, html_path: Optional[str] = None,
                         zone: Optional[Dict] = None) -> List[Dict]:
    """Post-render text-safety QA. Returns findings (dicts); writes evidence for
    ERROR and WARNING findings and a findings.json manifest under out_dir.
    `zone` defaults to resolve_safe_zone(None, width, height)."""
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    margin = round(DEFAULT_MARGIN_PX_1920 * width / 1920)
    zone = zone or resolve_safe_zone(None, width, height)
    path = html_path or os.path.join(project, "index.html")
    results: List[Dict] = []
    for f in static_findings(project, path):
        results.append({"severity": f["severity"], "code": f["code"], "frame": None, "time": None,
                        "scene": None, "bbox": None, "owners": [], "reason": f["detail"],
                        "where": f["where"], "source": "static"})
    with open(path, encoding="utf-8") as fh:
        root, _scripts, styles = parse_html(fh.read())
    rules = _css_rules("\n".join(styles))
    geometry = TraceGeometry(trace_doc, root)
    if trace_doc is None:
        results.append({"severity": ERROR, "code": "text_safety_no_trace", "frame": None, "time": None,
                        "scene": None, "bbox": None, "owners": [],
                        "reason": "no production trace: ink cannot be attributed to text", "source": "qa"})
    wanted = sample_frames(frames, fps, scenes, step)
    sampled = 0
    for idx, buf in iter_gray_frames(video, wanted, width, height):
        sampled += 1
        results.extend(frame_margin_findings(idx, buf, width=width, height=height, margin=margin,
                                             geometry=geometry, rules=rules,
                                             scene=scene_of(idx, scenes), fps=fps, zone=zone))
    if sampled != len(wanted):
        results.append({"severity": ERROR, "code": "frame_unreadable", "frame": None, "time": None,
                        "scene": None, "bbox": None, "owners": [],
                        "reason": "decoded %d of %d sampled frames" % (sampled, len(wanted)), "source": "qa"})
    summary = {"fps": fps, "margin_px": margin, "step_seconds": step, "frames_total": frames,
               "frames_sampled": len(wanted), "frames_decoded": sampled,
               "trace_geometry": geometry.available, "traced_elements": len(geometry.keys()) - geometry.canvas_count(),
               "canvas_items": geometry.canvas_count(),
               "zone": zone}
    _write_evidence(video, results, fps, width, height, out_dir, summary)
    return results


def _write_evidence(video, results, fps, width, height, out_dir, summary=None):
    manifest = []
    seen_frames = set()
    for r in results:
        r.setdefault("evidence", None)
        if r.get("frame") is None or r["severity"] == INFO:
            continue
        f, t = r["frame"], r["time"]
        full = os.path.join(out_dir, "frame-%04d-t%.3f-full.png" % (f, t))
        if f not in seen_frames:
            if not write_still(video, f, fps, full):
                r["evidence_error"] = "full frame not written: %s" % os.path.basename(full)
            seen_frames.add(f)
        x0, y0, x1, y1 = r["bbox"]
        crop = (max(0, x0 - EDGE_PAD), max(0, y0 - EDGE_PAD), min(width, x1 + EDGE_PAD), min(height, y1 + EDGE_PAD))
        who = _slug("-".join(r["owners"]) or r["classification"])
        crop_path = os.path.join(out_dir, "frame-%04d-t%.3f-%s-%s-crop.png" % (f, t, r["code"], who))
        if not write_still(video, f, fps, crop_path, crop):
            r["evidence_error"] = "crop not written: %s" % os.path.basename(crop_path)
        r["evidence"] = {"full_frame": os.path.basename(full), "crop": os.path.basename(crop_path),
                         "crop_box": list(crop)}
    for r in results:
        manifest.append({k: r.get(k) for k in ("severity", "code", "frame", "time", "scene", "side", "bbox",
                                              "pixels", "owners", "classification", "reason", "edge",
                                              "zone_status", "evidence", "evidence_error", "where",
                                              "source")})
    with open(os.path.join(out_dir, "findings.json"), "w", encoding="utf-8") as fh:
        json.dump({"summary": summary or {}, "findings": manifest}, fh, ensure_ascii=False, indent=2)
