"""Hook Gate for social-short projects (TikTok / Instagram Reels). Stdlib only.

Technical validation, not an editorial verdict:
  - static: the storyboard's `## Hook` block, the hook scene starting at 0, a marked
    visual (not text-only unless approved), no logo introduction, no generic opener;
  - render (pure, over trace states): the hook visual is on screen at frame 0, the
    hook has landed by LANDS_BY (<= 2.0 s), and no logo is visible before 2.0 s.

Whether the hook gives a real reason to keep watching is a human judgement, recorded
in meta.json → hook_review and required before a social video is ready to publish.
Nothing here scores, predicts or claims retention.

Composition markers (templates/social-short-ar/README.md):
  data-hook-visual  the visual that carries the hook (img, video, svg, canvas, or data-object)
  data-hook-line    the hook line, when HOOK_LINE is not `none`
  data-brand-logo   every publisher logo <img>
Each marked element needs an id so the production trace records it.
"""

from __future__ import annotations

import math
import os
import re
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from review import text_safety as ts

ERROR, WARNING, INFO = "ERROR", "WARNING", "INFO"
HOOK_TYPES = ("question", "stake", "number", "contrast", "visual-reveal", "consequence")
MAX_LANDS_BY = 2.0
NO_LOGO_BEFORE = 2.0
MAX_HOOK_WORDS = 9
VISIBLE_AT_ZERO = 0.3          # hook visual alpha at frame 0
LANDED = 0.95                  # alpha that counts as landed
MIN_VISUAL_AREA = 0.05         # hook visual box share of the frame at frame 0 (advisory)
BANNED_OPENERS = ("في هذا الفيديو", "مرحبا", "أهلا", "اهلا", "السلام عليكم", "تابع للنهاية",
                  "تابع حتى النهاية")
VISUAL_TAGS = ("img", "video", "svg", "canvas", "picture")
REVIEW_ANSWERS = ("visual_carries_hook", "states_stake_or_question", "true_to_payoff",
                  "readable_muted", "no_clickbait", "on_brand_tone")


def finding(sev: str, code: str, detail: str, **kw) -> Dict:
    out = {"severity": sev, "code": code, "detail": detail}
    out.update({k: v for k, v in kw.items() if v is not None})
    return out


# ---------------------------------------------------------------- storyboard and approvals

def parse_block(text: str, heading: str) -> Optional[Dict[str, str]]:
    """KEY: value lines under '## <heading>' (comments removed), or None if absent."""
    m = re.search(r"^##\s+%s\s*$(.*?)(?=^##\s|\Z)" % re.escape(heading), text, re.M | re.S)
    if not m:
        return None
    body = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S)
    return {k: v.strip() for k, v in re.findall(r"^([A-Z_]+):\s*(.*)$", body, re.M)}


def storyboard_block(project: str, heading: str) -> Optional[Dict[str, str]]:
    try:
        with open(os.path.join(project, "storyboard.md"), encoding="utf-8") as fh:
            return parse_block(fh.read(), heading)
    except OSError:
        return None


def _filled(value: Optional[str]) -> bool:
    return bool(value) and not value.startswith("[[")


def _seconds(value: Optional[str]) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def approval_status(obj, label: str) -> Tuple[bool, Optional[str]]:
    """(approved, problem) for a user approval {justification, approved_by, approved_at}."""
    if obj in (None, {}, ""):
        return False, None
    if not isinstance(obj, dict):
        return False, "%s must be an object" % label
    missing = [k for k in ("justification", "approved_by", "approved_at")
               if not isinstance(obj.get(k), str) or not obj[k].strip()]
    if missing:
        return False, "%s is missing %s" % (label, ", ".join(missing))
    try:
        datetime.fromisoformat(obj["approved_at"].replace("Z", "+00:00"))
    except ValueError:
        return False, "%s.approved_at is not an ISO-8601 time" % label
    return True, None


def review_status(meta: Optional[Dict]) -> Tuple[str, List[str]]:
    """meta.json → hook_review: ("approved" | "rejected" | "pending" | "invalid", problems).

    Written by the human reviewer at Gate 2. "approved" needs a reviewer, an ISO time
    and every editorial answer true."""
    rv = (meta or {}).get("hook_review")
    if rv in (None, {}, ""):
        return "pending", []
    if not isinstance(rv, dict):
        return "invalid", ["hook_review must be an object"]
    problems = []
    if rv.get("status") not in ("approved", "rejected"):
        problems.append("hook_review.status must be 'approved' or 'rejected'")
    if not isinstance(rv.get("reviewer"), str) or not rv["reviewer"].strip():
        problems.append("hook_review.reviewer is missing")
    try:
        datetime.fromisoformat(str(rv.get("at", "")).replace("Z", "+00:00"))
    except ValueError:
        problems.append("hook_review.at is not an ISO-8601 time")
    answers = rv.get("answers") if isinstance(rv.get("answers"), dict) else {}
    missing = [k for k in REVIEW_ANSWERS if not isinstance(answers.get(k), bool)]
    if missing:
        problems.append("hook_review.answers missing or not true/false: %s" % ", ".join(missing))
    if not problems and rv["status"] == "approved" and not all(answers[k] for k in REVIEW_ANSWERS):
        problems.append("hook_review is 'approved' but a criterion is false: %s"
                        % ", ".join(k for k in REVIEW_ANSWERS if not answers[k]))
    if problems:
        return "invalid", problems
    return rv["status"], []


# ---------------------------------------------------------------- composition model

def _text(node: ts.Node) -> str:
    parts = []
    for c in node.children:
        if isinstance(c, str):
            parts.append(c)
        elif c.tag not in ("script", "style"):
            parts.append(_text(c))
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _is_visual(node: ts.Node) -> bool:
    if node.tag in VISUAL_TAGS or "data-object" in node.attrs:
        return True
    return any(n.tag in VISUAL_TAGS or "data-object" in n.attrs for n in node.walk())


def _scene_of(node: ts.Node) -> Optional[ts.Node]:
    """The timed clip a node belongs to: itself when it is one (e.g. a root-level
    <video class="clip" data-start>, which HyperFrames requires), else its nearest ancestor."""
    n = node
    while n is not None:
        if "clip" in n.classes and "data-start" in n.attrs:
            return n
        n = n.parent
    return None


def handle_of(meta: Optional[Dict]) -> Optional[str]:
    """The publisher handle (assets/brand/<publisher>/brand.json → logoRules.handle)."""
    from design import publisher
    pub = publisher.of_meta(meta)
    return pub["handle"] if pub else None


def load_composition(project: str, handle: Optional[str] = None) -> Optional[Dict]:
    """Hook, logo, handle and media elements. handle: the publisher handle whose text
    marks handle elements (None: no element counts as the handle)."""
    try:
        with open(os.path.join(project, "index.html"), encoding="utf-8") as fh:
            root, _scripts, _styles = ts.parse_html(fh.read())
    except OSError:
        return None
    nodes = list(root.walk())
    comp_root = next((n for n in nodes if "data-composition-id" in n.attrs), None)
    scenes = []
    for n in nodes:
        if "clip" in n.classes and "data-start" in n.attrs:
            scenes.append({"node": n, "id": n.id, "start": _seconds(n.attrs.get("data-start")),
                           "duration": _seconds(n.attrs.get("data-duration")),
                           "visual": n.attrs.get("data-visual", "")})
    scenes.sort(key=lambda s: (s["start"] is None, s["start"] or 0))
    return {
        "root": root,
        "duration": _seconds(comp_root.attrs.get("data-duration")) if comp_root else None,
        "scenes": scenes,
        "hook_visual": [n for n in nodes if "data-hook-visual" in n.attrs],
        "hook_line": [n for n in nodes if "data-hook-line" in n.attrs],
        "logos": [n for n in nodes if "data-brand-logo" in n.attrs],
        "handles": [n for n in nodes if handle and n.direct_text() and handle.lower() in _text(n).lower()
                    and n.tag not in ("script", "style", "title")],
        "media": [n for n in nodes if n.tag in ("video", "img")],
    }


def trace_selectors(comp: Optional[Dict]) -> Dict[str, str]:
    """{id: '#id'} for every marked hook / logo / handle element and every media element
    (<video>/<img>) with an id, so text safety can attribute footage pixels to their media."""
    if not comp:
        return {}
    out = {}
    for group in ("hook_visual", "hook_line", "logos", "handles", "media"):
        for n in comp[group]:
            if n.id:
                out[n.id] = "#" + n.id
    return out


def _research_claims(project: str) -> List[str]:
    try:
        with open(os.path.join(project, "research.md"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return []
    return [m.group(1) for m in re.finditer(r"^\|\s*(C\d+)\s*\|\s*([^|]*)\|", text, re.M)
            if _filled(m.group(2).strip())]


# ---------------------------------------------------------------- static gate

def static_findings(project: str, meta: Optional[Dict]) -> List[Dict]:
    out: List[Dict] = []
    block = storyboard_block(project, "Hook")
    handle = handle_of(meta)
    comp = load_composition(project, handle)
    if block is None:
        out.append(finding(ERROR, "hook_block_missing", "storyboard.md has no '## Hook' block"))
        block = {}
    text_only_ok, problem = approval_status((meta or {}).get("hook_text_only"), "hook_text_only")
    if problem:
        out.append(finding(ERROR, "hook_text_only_invalid", problem))

    if block:
        if block.get("HOOK_TYPE") not in HOOK_TYPES:
            out.append(finding(ERROR, "hook_type_invalid", "HOOK_TYPE must be one of %s" % ", ".join(HOOK_TYPES),
                               observed=block.get("HOOK_TYPE")))
        if not _filled(block.get("HOOK_VISUAL")):
            out.append(finding(ERROR, "hook_visual_missing", "HOOK_VISUAL must name what is on screen at 0.0 s"))
        lands = _seconds(block.get("LANDS_BY"))
        if lands is None or lands <= 0:
            out.append(finding(ERROR, "hook_lands_by_invalid", "LANDS_BY must be a number of seconds",
                               observed=block.get("LANDS_BY")))
        elif lands > MAX_LANDS_BY:
            out.append(finding(ERROR, "hook_lands_late", "LANDS_BY %.2fs exceeds %.1fs" % (lands, MAX_LANDS_BY)))
        payoff = _seconds(block.get("PAYOFF_AT"))
        duration = comp["duration"] if comp else None
        if payoff is None or (lands is not None and payoff <= lands) or \
                (duration is not None and payoff >= duration):
            out.append(finding(ERROR, "hook_payoff_invalid",
                               "PAYOFF_AT must be after LANDS_BY and before the end of the video",
                               observed=block.get("PAYOFF_AT")))
        claim = (block.get("HOOK_CLAIM") or "").strip()
        if not _filled(claim):
            out.append(finding(ERROR, "hook_claim_missing", "HOOK_CLAIM must be a claim id or `none`"))
        elif claim.lower() != "none" and claim not in _research_claims(project):
            out.append(finding(ERROR, "hook_claim_unverified",
                               "HOOK_CLAIM %s is not a filled claim in research.md §2" % claim))
        line = (block.get("HOOK_LINE") or "").strip()
        if not _filled(line):
            out.append(finding(ERROR, "hook_line_missing", "HOOK_LINE must be the line or `none`"))
        elif line.lower() != "none":
            if len(line.split()) > MAX_HOOK_WORDS:
                out.append(finding(WARNING, "hook_line_long", "HOOK_LINE has %d words (max %d)"
                                   % (len(line.split()), MAX_HOOK_WORDS)))
            if comp and not comp["hook_line"]:
                out.append(finding(ERROR, "hook_line_unmarked",
                                   "HOOK_LINE is set but no element carries data-hook-line"))

    if comp is None:
        out.append(finding(ERROR, "hook_no_composition", "index.html missing"))
        return out
    scenes = [s for s in comp["scenes"] if s["start"] is not None]
    if not scenes:
        out.append(finding(ERROR, "hook_no_scene", "no timed scene (.clip with data-start)"))
        return out
    first = scenes[0]
    if first["start"] > 1e-6:
        out.append(finding(ERROR, "hook_starts_late", "the first scene starts at %.2fs, not 0" % first["start"],
                           where=first["id"]))
    hook_scenes = [s for s in scenes if s["start"] <= 1e-6]
    hook_nodes = [s["node"] for s in hook_scenes]

    def in_hook(n):
        return _scene_of(n) in hook_nodes

    if any(s["visual"] == "text" for s in hook_scenes) and not text_only_ok:
        out.append(finding(ERROR, "hook_text_only", "the hook scene is data-visual=\"text\"; a text-only hook "
                           "needs meta.json → hook_text_only {justification, approved_by, approved_at}"))
    visuals = [n for n in comp["hook_visual"] if in_hook(n)]
    if not visuals:
        out.append(finding(ERROR, "hook_visual_unmarked", "no element with data-hook-visual in the scene at 0 s"))
    elif not any(_is_visual(n) for n in visuals) and not text_only_ok:
        out.append(finding(ERROR, "hook_visual_is_text", "data-hook-visual marks text only; mark the image, "
                           "footage, object or data that carries the hook"))
    for n in comp["hook_line"]:
        if not in_hook(n):
            out.append(finding(ERROR, "hook_line_outside_hook", "data-hook-line is not in the scene at 0 s",
                               where=n.id or n.tag))
    for n in visuals + comp["hook_line"] + comp["logos"] + comp["handles"]:
        if not n.id:
            out.append(finding(ERROR, "hook_marker_needs_id",
                               "<%s> needs an id so the production trace records it" % n.tag,
                               observed=_text(n)[:40] or n.attrs.get("src")))
    for n in comp["logos"]:
        scene = _scene_of(n)
        start = _seconds(scene.attrs.get("data-start")) if scene is not None else None
        if start is None or start < NO_LOGO_BEFORE:
            out.append(finding(ERROR, "hook_logo_intro",
                               "logo %s is in a scene that starts before %.1fs (or outside any scene): "
                               "no logo introduction" % (n.id or n.attrs.get("src"), NO_LOGO_BEFORE)))
    if not comp["handles"]:
        out.append(finding(ERROR, "handle_missing", "no element shows the publisher handle %s"
                           % (handle or "(meta.json → publisher has no profile)")))
    opening = " ".join([_text(n) for n in hook_nodes] + [block.get("HOOK_LINE") or ""])
    for phrase in BANNED_OPENERS:
        if phrase in opening:
            out.append(finding(ERROR, "hook_generic_opener", "generic opener in the hook: %s" % phrase))
    return out


# ---------------------------------------------------------------- render gate (pure)

State = Callable[[str, int], Tuple[Optional[float], Optional[Tuple[float, float, float, float]]]]


def render_findings(state: State, *, fps: float, frames: int, width: int, height: int,
                    lands_by: Optional[float], visual_ids: List[str], line_ids: List[str],
                    logo_ids: List[str]) -> List[Dict]:
    """Hook timing from trace states. state(key, frame) -> (alpha, box (x0, y0, x1, y1))."""
    out: List[Dict] = []
    lands_by = MAX_LANDS_BY if lands_by is None else min(lands_by, MAX_LANDS_BY)
    land_f = min(frames - 1, int(math.ceil(lands_by * fps - 1e-9)))

    def alpha(key, f):
        a, _box = state(key, f)
        return a

    for key in visual_ids + line_ids + logo_ids:
        if alpha(key, 0) is None and alpha(key, land_f) is None:
            out.append(finding(ERROR, "hook_untraced", "%s has no trace track (re-trace the project)" % key,
                               where=key))
    if visual_ids:
        a0 = max((alpha(k, 0) or 0.0) for k in visual_ids)
        if a0 < VISIBLE_AT_ZERO:
            first = next((f for f in range(frames) if max((alpha(k, f) or 0.0) for k in visual_ids)
                          >= VISIBLE_AT_ZERO), None)
            out.append(finding(ERROR, "hook_visual_late",
                               "the hook visual is not on screen at frame 0 (alpha %.2f)%s" % (
                                   a0, "" if first is None else "; it appears at %.2fs" % (first / fps)),
                               frame=0, observed=round(a0, 3)))
        else:
            areas = []
            for k in visual_ids:
                a, box = state(k, 0)
                if a and box:
                    w = max(0.0, min(box[2], width) - max(box[0], 0))
                    h = max(0.0, min(box[3], height) - max(box[1], 0))
                    areas.append(w * h / float(width * height))
            if areas and max(areas) < MIN_VISUAL_AREA:
                out.append(finding(WARNING, "hook_visual_small",
                                   "the hook visual covers %.1f%% of the frame at 0 s" % (100 * max(areas)),
                                   frame=0))
        if max((alpha(k, land_f) or 0.0) for k in visual_ids) < LANDED:
            out.append(finding(ERROR, "hook_not_landed", "the hook visual is not fully visible at %.2fs"
                               % (land_f / fps), frame=land_f))
    for k in line_ids:
        a = alpha(k, land_f) or 0.0
        if a < LANDED:
            out.append(finding(ERROR, "hook_line_late", "hook line %s is at alpha %.2f at %.2fs (must land by %.1fs)"
                               % (k, a, land_f / fps, lands_by), frame=land_f, where=k))
    logo_limit = min(frames, int(round(NO_LOGO_BEFORE * fps)))
    for k in logo_ids:
        f = next((f for f in range(logo_limit) if (alpha(k, f) or 0.0) > 0.01 and state(k, f)[1]), None)
        if f is not None:
            out.append(finding(ERROR, "hook_logo_intro", "logo %s is visible at %.2fs (no logo before %.1fs)"
                               % (k, f / fps, NO_LOGO_BEFORE), frame=f, where=k))
    return out
