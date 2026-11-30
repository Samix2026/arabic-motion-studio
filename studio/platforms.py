"""Social short-form (TikTok / Instagram Reels) support.

Everything here applies only to projects whose meta.json sets
"profile": "social-short" (templates/social-short-ar/README.md). Other projects
never reach these checks.

- Presets: templates/social-short-ar/presets/<platform>.json, merged into
  meta.json without overwriting values the project already has.
- Duration policy: per enabled platform, from outputs.platforms.<p>.duration
  (target_s, preferred_s, max_s, max_narration_wps). Values live in data, so they
  can be refined from retention analytics without code changes. Over max_s needs a
  user-approved meta.json → duration_exception.
- Publisher identity and asset integrity: meta.json → publisher names a profile in
  assets/brand/<id>/ (design/publisher.py); its font is the required family, and
  logos and font files must be hash-identical to that folder's SHA256SUMS. Logo
  size, clear-space and variant rules come from the profile's publisherChecks.
- Covers: one PNG per enabled platform from the composition itself
  (HyperFrames snapshot, so Arabic is shaped by the browser), plus the
  Instagram 3:4 grid crop.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import tempfile
from typing import Dict, List, Optional, Tuple

from design import hook, publisher
from studio import prerender

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESETS_DIR = os.path.join(_ROOT, "templates", "social-short-ar", "presets")
PROFILE = "social-short"
DEFAULT_COVER_TIME_S = 2.0      # the hook has landed by 2.0 s
SIZE = (1080, 1920)

_IMG = re.compile(r"<img\b[^>]*>", re.I)
_SRC = re.compile(r'\bsrc="([^"]+)"')
_FACE = re.compile(r"@font-face\s*\{(.*?)\}", re.S)
_ROOT_DURATION = re.compile(r'<div\b[^>]*data-composition-id[^>]*>', re.S)


def _f(sev: str, code: str, msg: str, **kw) -> Dict:
    return prerender.finding(sev, code, msg, source="social", **kw)


def _read_json(path: str) -> Optional[Dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def meta_of(project: str) -> Optional[Dict]:
    return _read_json(os.path.join(project, "meta.json"))


def is_social(meta: Optional[Dict]) -> bool:
    return isinstance(meta, dict) and meta.get("profile") == PROFILE


# ---------------------------------------------------------------- presets

def preset_names() -> List[str]:
    return sorted(n[:-5] for n in os.listdir(PRESETS_DIR) if n.endswith(".json"))


def load_preset(name: str) -> Dict:
    if name not in preset_names():
        raise ValueError("unknown preset %r (available: %s)" % (name, ", ".join(preset_names())))
    return _read_json(os.path.join(PRESETS_DIR, name + ".json"))


def _fill(dst: Dict, src: Dict) -> None:
    for k, v in src.items():
        if k not in dst:
            dst[k] = copy.deepcopy(v)
        elif isinstance(dst[k], dict) and isinstance(v, dict):
            _fill(dst[k], v)


def apply_presets(meta: Optional[Dict], names: List[str], publisher_id: Optional[str] = None) -> Dict:
    """meta with every named preset merged in; values already in meta win.

    publisher_id (optional) fills meta.json → publisher and production.typography from
    that publisher profile, again without overwriting values the project already has."""
    out = copy.deepcopy(meta) if meta else {}
    for name in names:
        _fill(out, load_preset(name))
    if publisher_id is not None:
        pub = publisher.load(publisher_id)
        if pub is None:
            raise ValueError("unknown publisher %r (available: %s)"
                             % (publisher_id, ", ".join(publisher.available()) or "none"))
        _fill(out, {"publisher": pub["id"], "production": {"typography": pub["font"]}})
    return out


# ---------------------------------------------------------------- duration policy

def policies(meta: Dict) -> List[Tuple[str, Dict]]:
    """[(platform, duration policy)] for every enabled platform that declares one."""
    platforms = ((meta.get("outputs") or {}).get("platforms") or {})
    return [(name, p["duration"]) for name, p in sorted(platforms.items())
            if isinstance(p, dict) and p.get("enabled") and isinstance(p.get("duration"), dict)]


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def policy_problems(policy: Dict) -> List[str]:
    pref = policy.get("preferred_s")
    out = [k for k in ("target_s", "max_s") if not _num(policy.get(k))]
    if not (isinstance(pref, list) and len(pref) == 2 and all(_num(x) for x in pref) and pref[0] <= pref[1]):
        out.append("preferred_s")
    if "max_narration_wps" in policy and not _num(policy["max_narration_wps"]):
        out.append("max_narration_wps")
    if not out and not (pref[0] <= policy["target_s"] <= pref[1] <= policy["max_s"]):
        out.append("order (preferred_s[0] <= target_s <= preferred_s[1] <= max_s)")
    return out


def exception_status(meta: Dict) -> Tuple[bool, Optional[str]]:
    """(approved, problem) for meta.json → duration_exception. Written by the user only."""
    return hook.approval_status(meta.get("duration_exception"), "duration_exception")


storyboard_block = hook.storyboard_block


def composition_duration(project: str) -> Optional[float]:
    try:
        with open(os.path.join(project, "index.html"), encoding="utf-8") as fh:
            m = _ROOT_DURATION.search(fh.read())
    except OSError:
        return None
    d = re.search(r'data-duration="([0-9.]+)"', m.group(0)) if m else None
    return float(d.group(1)) if d else None


def duration_findings(meta: Dict, planned: Optional[Dict[str, str]], duration: Optional[float]) -> List[Dict]:
    """Duration policy against the storyboard plan and the composition length. Pure."""
    out: List[Dict] = []
    pols = policies(meta)
    if not pols:
        return [_f(prerender.ERROR, "social_no_platform",
                   "no enabled platform with a duration policy (apply the tiktok / instagram_reels presets)")]
    approved, problem = exception_status(meta)
    if problem:
        out.append(_f(prerender.ERROR, "duration_exception_invalid", problem))
    if planned is None:
        out.append(_f(prerender.ERROR, "duration_block_missing",
                      "storyboard.md has no '## Duration' block (PLANNED_S, FITS_IDEA, EXCEPTION)"))
        planned = {}
    plan_s = None
    if planned:
        try:
            plan_s = float(planned.get("PLANNED_S", ""))
        except ValueError:
            out.append(_f(prerender.ERROR, "duration_plan_invalid", "PLANNED_S must be a number of seconds",
                          observed=planned.get("PLANNED_S")))
        if not planned.get("FITS_IDEA") or planned["FITS_IDEA"].startswith("[["):
            out.append(_f(prerender.WARNING, "duration_fit_unstated",
                          "FITS_IDEA is empty: say why this length carries the idea without padding or rushing"))
        exc_text = planned.get("EXCEPTION", "none").strip().lower()
        if exc_text not in ("", "none") and not approved:
            out.append(_f(prerender.ERROR, "duration_exception_unapproved",
                          "storyboard requests a duration exception but meta.json has no user-approved "
                          "duration_exception", observed=planned.get("EXCEPTION")))
    if duration is not None and plan_s is not None and abs(plan_s - duration) > 1.0:
        out.append(_f(prerender.WARNING, "duration_plan_mismatch",
                      "composition is %.2fs but PLANNED_S is %.2fs" % (duration, plan_s)))
    for name, pol in pols:
        bad = policy_problems(pol)
        if bad:
            out.append(_f(prerender.ERROR, "duration_policy_invalid", "%s: invalid %s" % (name, ", ".join(bad))))
            continue
        for label, value in (("composition", duration), ("PLANNED_S", plan_s)):
            if value is None:
                continue
            if value > pol["max_s"] + 1e-6:
                if approved:
                    out.append(_f(prerender.INFO, "duration_exception_approved",
                                  "%s: %s %.2fs exceeds the %ss standard maximum under an approved exception"
                                  % (name, label, value, pol["max_s"])))
                else:
                    out.append(_f(prerender.ERROR, "duration_over_max",
                                  "%s: %s %.2fs exceeds the %ss standard maximum; needs a justification and "
                                  "the user's approval in meta.json → duration_exception"
                                  % (name, label, value, pol["max_s"])))
            elif value < pol["preferred_s"][0] - 1e-6 and label == "composition":
                out.append(_f(prerender.WARNING, "duration_short",
                              "%s: %.2fs is below the preferred %s–%ss; check the idea is complete (do not pad)"
                              % (name, value, pol["preferred_s"][0], pol["preferred_s"][1])))
    return out


def narration_findings(project: str, ctx: Dict, meta: Dict) -> List[Dict]:
    """Narration faster than max_narration_wps in any scene (needs word timings; else none)."""
    from review import inputs
    limits = [p["max_narration_wps"] for _n, p in policies(meta) if _num(p.get("max_narration_wps"))]
    path = inputs.discover_timings(project)
    if not limits or not path:
        return []
    words = (_read_json(path) or {}).get("words") or []
    limit, fps, out = min(limits), ctx["fps"], []
    for s in ctx.get("scenes") or []:
        lo, hi = s["start"] / fps * 1000, s["end"] / fps * 1000
        ws = [w for w in words if lo <= w.get("start_ms", -1) < hi]
        if len(ws) < 4:
            continue
        span = (max(w["end_ms"] for w in ws) - min(w["start_ms"] for w in ws)) / 1000.0
        rate = len(ws) / span if span > 0 else float("inf")
        if rate > limit:
            out.append(_f(prerender.WARNING, "narration_rushed",
                          "scene %s: %.2f words/s exceeds %.2f; cut a beat or request an exception instead"
                          % (s.get("id"), rate, limit), scene=s.get("id"), observed=round(rate, 2)))
    return out


# ---------------------------------------------------------------- publisher identity and integrity

def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def verified_hashes(pub: Dict) -> Dict[str, str]:
    """{sha256: path relative to the publisher folder} from its SHA256SUMS."""
    return publisher.verified_hashes(pub)


def identity_findings(project: str, meta: Dict) -> List[Dict]:
    out: List[Dict] = []
    pub = publisher.of_meta(meta)
    if pub is None:
        return [_f(prerender.ERROR, "publisher_missing",
                   "meta.json → publisher must name a publisher profile in assets/brand/<id>/brand.json "
                   "(available: %s)" % (", ".join(publisher.available()) or "none"),
                   observed=meta.get("publisher"))]
    font = pub["font"]
    typo = (meta.get("production") or {}).get("typography")
    typo = typo.get("family") if isinstance(typo, dict) else typo
    if typo != font:
        out.append(_f(prerender.ERROR, "social_font", "meta.json → production.typography must be %r "
                      "(publisher %s)" % (font, pub["id"]), observed=typo))
    try:
        with open(os.path.join(project, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
    except OSError:
        return out
    known = verified_hashes(pub)
    imgs = [(tag, m.group(1)) for tag in _IMG.findall(html) for m in [_SRC.search(tag)] if m]
    refs = [("logo", src, True) for tag, src in imgs if "data-brand-logo" in tag]
    refs += [("img", src, False) for tag, src in imgs if "data-brand-logo" not in tag]
    refs += [("font", u, True) for body in _FACE.findall(html) if font and font in body
             for u in re.findall(r"url\(\s*[\"']?([^\"')]+)[\"']?\s*\)", body)]
    for kind, ref, must_match in refs:
        path = os.path.normpath(os.path.join(project, ref))
        if not os.path.isfile(path):
            continue                       # the build stage already reports missing files
        rel = known.get(sha256(path))
        if must_match and rel is None:
            out.append(_f(prerender.ERROR, "brand_%s_unverified" % kind,
                          "%s is not byte-identical to a verified %s asset (assets/brand/%s/SHA256SUMS)"
                          % (ref, pub["company"] or pub["id"], pub["id"]), prop=ref))
        elif not must_match and rel and rel.startswith("logo" + os.sep):
            out.append(_f(prerender.ERROR, "brand_logo_unmarked",
                          "%s is a %s logo without data-brand-logo (and an id)" % (ref, pub["company"] or pub["id"]),
                          prop=ref))
    comp = hook.load_composition(project, pub["handle"])
    for n in (comp or {}).get("logos", []):
        if n.tag != "img":
            out.append(_f(prerender.ERROR, "brand_logo_not_file",
                          "data-brand-logo on <%s>: logos are the verified files, never redrawn" % n.tag,
                          prop=n.id or None))
    return out


def trace_selectors(project: str) -> Dict[str, str]:
    """Hook, logo and handle elements the trace must record. Empty for non-social projects."""
    meta = meta_of(project)
    if not is_social(meta):
        return {}
    return hook.trace_selectors(hook.load_composition(project, hook.handle_of(meta)))


def _as_findings(items: List[Dict]) -> List[Dict]:
    return [_f(i["severity"], i["code"], i["detail"], frame=i.get("frame"), prop=i.get("where"),
               observed=i.get("observed")) for i in items]


def build_findings(project: str) -> List[Dict]:
    """Static social checks for the build stage. Empty for non-social projects."""
    meta = meta_of(project)
    if not is_social(meta):
        return []
    from narration import source
    return (identity_findings(project, meta)
            + duration_findings(meta, storyboard_block(project, "Duration"), composition_duration(project))
            + _as_findings(hook.static_findings(project, meta))
            + _as_findings(source.check(project, meta, composition_duration(project))))


# ---------------------------------------------------------------- render brand checks (pure)

# Logo rules (minimum size, clear space, variant vs field, mark share of the file
# height) are publisher data: assets/brand/<id>/brand.json → publisherChecks, with
# defaults in design/publisher.py. studio/tests/test_platforms.py re-measures every
# profile's markShare from its verified files.
CLEAR_SPACE_DEVIATION = 32     # luma difference that counts as another element
CLEAR_SPACE_MAX_SHARE = 0.005   # nothing may sit in the clear space; allow antialiasing only
HANDLE_MIN_CONTRAST = 3.0      # WCAG large text; the handle is 32 px
HANDLE_MIN_HEIGHT = 28         # px line box at 1080 wide
HANDLE_SHOWN = 0.95            # handle opacity that counts as shown (fades are transitions)
DEFAULT_MAX_HOLD_S = 3.0


def logo_kind(rel: str, checks: Optional[Dict] = None) -> Tuple[Optional[str], str, Optional[float]]:
    """(kind, variant, mark share of the file height) for a verified logo file."""
    checks = checks or publisher.DEFAULT_CHECKS
    name = os.path.basename(rel)
    kind = next((k for k in checks["logoKinds"] if name.startswith(k)), None)
    share = checks["markShare"].get("%s%s" % (kind, os.path.splitext(name)[1])) if kind else None
    return kind, "white" if "-white" in name else "color", share


def _region(gray: bytes, width: int, height: int, box) -> List[int]:
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(width, x1), min(height, y1)
    out: List[int] = []
    for y in range(y0, y1):
        out.extend(gray[y * width + x0:y * width + x1])
    return out


def _median(values: List[int]) -> int:
    return sorted(values)[len(values) // 2]


def logo_render_findings(key: str, kind: Optional[str], variant: str, box, gray: bytes,
                         width: int, height: int, t: float, share: Optional[float] = 1.0,
                         checks: Optional[Dict] = None) -> List[Dict]:
    """Size, clear space and variant-vs-background for one visible logo. Pure.
    share: the mark glyph's share of the box height (publisherChecks.markShare);
    checks: the publisher's publisherChecks (defaults: design/publisher.py)."""
    checks = checks or publisher.DEFAULT_CHECKS
    logo_min = checks["logoMin"]
    out: List[Dict] = []
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if kind in logo_min:
        dim, minimum = logo_min[kind]
        size = w if dim == "width" else h * (share or 1.0)
        if size < minimum - 0.5:
            out.append(_f(prerender.ERROR, "logo_too_small", "%s (%s) is %d px %s at %.2fs; minimum %d px"
                          % (key, kind, size, dim, t, minimum), prop=key, observed=round(size)))
    if share is None:                  # avatar: the field is the clear space
        return out
    u = checks["clearSpaceU"] * h * share
    ring: List[int] = []
    bx0, by0, bx1, by1 = (int(round(v)) for v in (x0, y0, x1, y1))
    ex0, ey0 = max(0, int(round(x0 - u))), max(0, int(round(y0 - u)))
    ex1, ey1 = min(width, int(round(x1 + u))), min(height, int(round(y1 + u)))
    for y in range(ey0, ey1):
        row = gray[y * width:(y + 1) * width]
        inside_rows = by0 <= y < by1
        for x in range(ex0, ex1):
            if inside_rows and bx0 <= x < bx1:
                continue
            ring.append(row[x])
    if not ring:
        return out
    bg = _median(ring)
    share = sum(1 for v in ring if abs(v - bg) > CLEAR_SPACE_DEVIATION) / float(len(ring))
    if share > CLEAR_SPACE_MAX_SHARE:
        out.append(_f(prerender.ERROR, "logo_clear_space",
                      "%s: %.1f%% of its clear space (1u = %d px) is occupied at %.2fs"
                      % (key, 100 * share, round(u), t), prop=key, observed=round(share, 3)))
    if variant == "color" and bg < checks["colorVariantMinBg"]:
        out.append(_f(prerender.ERROR, "logo_variant_mismatch",
                      "%s: the color version sits on a dark field (luma %d); use the -white version" % (key, bg),
                      prop=key, observed=bg))
    elif variant == "white" and bg > checks["whiteVariantMaxBg"]:
        out.append(_f(prerender.ERROR, "logo_variant_mismatch",
                      "%s: the white version sits on a light field (luma %d); use the color version" % (key, bg),
                      prop=key, observed=bg))
    return out


def _lum(v: int) -> float:
    c = v / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def contrast_ratio(values: List[int]) -> Optional[float]:
    """Approximate WCAG contrast between the text ink and the field inside a text box
    (gray luma, 1st vs 99th percentile)."""
    if len(values) < 20:
        return None
    s = sorted(values)
    lo, hi = s[len(s) // 100], s[-1 - len(s) // 100]
    return round((_lum(hi) + 0.05) / (_lum(lo) + 0.05), 2)


def cover_crop_findings(platform: str, frame: int, fps: float, text_boxes: Dict[str, tuple],
                        crop: Tuple[int, int, int, int]) -> List[Dict]:
    """Text visible at the cover frame must lie inside the grid crop (w, h, x, y). Pure."""
    w, h, cx, cy = crop
    out = []
    for key, (x0, y0, x1, y1) in sorted(text_boxes.items()):
        if x0 < cx - 0.5 or y0 < cy - 0.5 or x1 > cx + w + 0.5 or y1 > cy + h + 0.5:
            out.append(_f(prerender.ERROR, "cover_text_cropped",
                          "%s: %s at %.2fs (y %d–%d) falls outside the %dx%d grid crop (y %d–%d)"
                          % (platform, key, frame / fps, y0, y1, w, h, cy, cy + h),
                          frame=frame, prop=key))
    return out


def padding_findings(holds: List[Dict], meta: Dict) -> List[Dict]:
    """Long rendered holds read as padding. Advisory: never rejects a short video."""
    limits = [p.get("max_hold_s", DEFAULT_MAX_HOLD_S) for _n, p in policies(meta)]
    limit = min([x for x in limits if _num(x)] or [DEFAULT_MAX_HOLD_S])
    return [_f(prerender.WARNING, "duration_padding",
               "near-still for %.1fs (%.1f–%.1fs): cut it rather than pad the video" % (
                   h["duration"], h["start"], h["end"]), frame=None, observed=h["duration"])
            for h in holds if h["duration"] >= limit]


# ---------------------------------------------------------------- post-render social QA

def _review_findings(meta: Dict) -> List[Dict]:
    status, problems = hook.review_status(meta)
    if status == "invalid":
        return [_f(prerender.ERROR, "hook_review_invalid", "; ".join(problems))]
    if status == "rejected":
        return [_f(prerender.ERROR, "hook_review_rejected", "the human hook review rejected this cut")]
    if status == "pending":
        return [_f(prerender.INFO, "hook_review_pending", "technical hook checks only; a human hook_review "
                   "approval is required before this video is ready to publish")]
    return [_f(prerender.INFO, "hook_review_approved", "human hook review approved")]


def _first_visible(state, key: str, frames: int, step: int) -> Optional[int]:
    best, best_a = None, 0.01
    for f in range(0, frames, step):
        a, box = state(key, f)
        if a is not None and box and a > best_a:
            best, best_a = f, a
            if a >= 0.99:
                break
    return best


def qa_findings(project: str, path: str, ctx: Dict) -> List[Dict]:
    """Post-render social checks. Empty for non-social projects."""
    meta = meta_of(project)
    if not is_social(meta):
        return []
    from review import pixels, text_safety as ts
    from studio import production as P
    fps, frames, width, height = ctx["fps"], ctx["frames"], ctx["width"], ctx["height"]
    out = narration_findings(project, ctx, meta) + _review_findings(meta)
    w, h = pixels.analysis_size(width, height)
    still = pixels.near_still(path, w, h)
    if still is not None:
        out += padding_findings(still["holds"], meta)
    doc, problem = P.load_text_safety_trace(project, ctx)
    if problem is not None:
        return out + [_f(prerender.ERROR, "social_trace_unusable",
                         "hook and brand render checks need the production trace: %s" % problem)]
    with open(os.path.join(project, "index.html"), encoding="utf-8") as fh:
        root, _scripts, styles = ts.parse_html(fh.read())
    rules = ts._css_rules("\n".join(styles))
    geo = ts.TraceGeometry(doc, root)
    pub = publisher.of_meta(meta)
    handle = pub["handle"] if pub else None
    comp = hook.load_composition(project, handle)
    ids = {g: [n.id for n in comp[g] if n.id] for g in ("hook_visual", "hook_line", "logos", "handles")}
    block = storyboard_block(project, "Hook") or {}
    try:
        lands_by = float(block.get("LANDS_BY"))
    except (TypeError, ValueError):
        lands_by = None
    out += _as_findings(hook.render_findings(geo.state, fps=fps, frames=frames, width=width, height=height,
                                             lands_by=lands_by, visual_ids=ids["hook_visual"],
                                             line_ids=ids["hook_line"], logo_ids=ids["logos"]))
    # frames to decode: each logo once, the handle every second, each grid cover
    known = verified_hashes(pub) if pub else {}
    checks = pub["checks"] if pub else None
    logos = []
    for n in comp["logos"]:
        src = os.path.normpath(os.path.join(project, n.attrs.get("src", "")))
        rel = known.get(sha256(src)) if n.id and os.path.isfile(src) else None
        f = _first_visible(geo.state, n.id, frames, max(1, int(fps // 10))) if rel else None
        if f is not None:
            logos.append((n.id, logo_kind(rel, checks), f))
    handle_frames = list(range(0, frames, max(1, int(round(fps)))))
    covers_ = [(c, int(round(c["time_s"] * fps))) for c in cover_plan(meta, frames / float(fps))
               if c["grid_crop"]]
    wanted = sorted({f for _k, _kv, f in logos} | set(handle_frames))
    gray = dict(ts.iter_gray_frames(path, wanted, width, height))
    for key, (kind, variant, share), f in logos:
        if f in gray:
            out += logo_render_findings(key, kind, variant, geo.state(key, f)[1], gray[f], width, height,
                                        f / fps, share, checks)
    unreadable, hidden, small = [], [], []
    for f in handle_frames:
        visible = [(k, geo.state(k, f)[1]) for k in ids["handles"]
                   if (geo.state(k, f)[0] or 0) >= HANDLE_SHOWN and geo.state(k, f)[1]]
        if not visible:
            hidden.append(f / fps)
            continue
        ratios = [(contrast_ratio(_region(gray[f], width, height, box)) or 0.0, k, box)
                  for k, box in visible if f in gray]
        if ratios:
            best = max(ratios)
            if best[0] < HANDLE_MIN_CONTRAST:
                unreadable.append((f / fps, best[1], best[0]))
            if best[2][3] - best[2][1] < HANDLE_MIN_HEIGHT:
                small.append((f / fps, best[1]))
    if ids["handles"] and len(hidden) == len(handle_frames):
        out.append(_f(prerender.ERROR, "handle_not_visible", "%s is never visible" % handle))
    elif hidden:
        out.append(_f(prerender.WARNING, "handle_hidden", "%s is not visible at %s s"
                      % (handle, ", ".join("%.0f" % t for t in hidden[:8]))))
    if unreadable:
        t, k, r = min(unreadable, key=lambda x: x[2])
        out.append(_f(prerender.ERROR, "handle_unreadable", "%s contrast %.2f:1 (minimum %.1f:1) at %.2fs, %d "
                      "sampled second(s)" % (k, r, HANDLE_MIN_CONTRAST, t, len(unreadable)), prop=k, observed=r))
    if small:
        out.append(_f(prerender.ERROR, "handle_too_small", "%s is under %d px tall at %.2fs"
                      % (small[0][1], HANDLE_MIN_HEIGHT, small[0][0]), prop=small[0][1]))
    for c, f in covers_:
        f = min(f, frames - 1)
        boxes = {}
        for k in geo.keys():
            a, box = geo.state(k, f)
            if a and a > 0.01 and box and ts._classify_owner(geo.nodes.get(k), rules)[0] == "text":
                boxes[k] = box
        out += cover_crop_findings(c["platform"], f, fps, boxes, grid_crop_box(width, height, c["grid_crop"]))
    return out


# ---------------------------------------------------------------- covers

def cover_plan(meta: Dict, duration: Optional[float]) -> List[Dict]:
    """[{platform, time_s, file, grid_crop}] for every enabled platform with a cover entry."""
    platforms = ((meta.get("outputs") or {}).get("platforms") or {})
    out = []
    for name, p in sorted(platforms.items()):
        if not (isinstance(p, dict) and p.get("enabled") and isinstance(p.get("cover"), dict)):
            continue
        c = p["cover"]
        t = c.get("time_s")
        t = DEFAULT_COVER_TIME_S if t is None else float(t)
        if duration is not None:
            t = min(max(0.0, t), max(0.0, duration - 1.0 / 30))
        out.append({"platform": name, "time_s": round(t, 3),
                    "file": c.get("file") or "renders/covers/%s.png" % name,
                    "grid_crop": c.get("grid_crop")})
    return out


def grid_crop_box(width: int, height: int, ratio: str) -> Tuple[int, int, int, int]:
    """(w, h, x, y) of the centered crop for a 'W:H' grid ratio, e.g. 3:4 → 1080x1440 at y 240."""
    rw, rh = (int(x) for x in ratio.split(":"))
    w, h = width, int(round(width * rh / rw))
    if h > height:
        h, w = height, int(round(height * rw / rh))
    return w, h, (width - w) // 2, (height - h) // 2


def covers(project: str) -> Dict:
    """Write platform covers from the composition. Returns a report; never touches the render."""
    from studio import production as P
    from review import process
    project = os.path.abspath(project)        # ffmpeg runs with cwd = the cover folder
    meta = meta_of(project)
    if not is_social(meta):
        return {"ok": False, "reason": "not a social-short project", "covers": []}
    plan = cover_plan(meta, composition_duration(project))
    if not plan:
        return {"ok": False, "reason": "no enabled platform declares a cover", "covers": []}
    report, ok = [], True
    for times in sorted({c["time_s"] for c in plan}):
        tmp = tempfile.mkdtemp(prefix="ms-cover-")
        try:
            snap = P.snapshot(project, [times], tmp)
            for c in (c for c in plan if c["time_s"] == times):
                entry = dict(c)
                if not snap["ok"]:
                    entry["error"] = snap["reason"]
                    ok = False
                    report.append(entry)
                    continue
                dst = os.path.join(project, c["file"])
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(snap["files"][0], dst)
                entry["size"] = _png_size(dst)
                if tuple(entry["size"] or ()) != SIZE:
                    entry["error"] = "cover is %s, expected %dx%d" % (entry["size"], SIZE[0], SIZE[1])
                    ok = False
                if c["grid_crop"]:
                    w, h, x, y = grid_crop_box(SIZE[0], SIZE[1], c["grid_crop"])
                    grid = dst[:-4] + "-grid.png"
                    rc, _o, err = process._run_bounded(
                        [process.which_ffmpeg(), "-v", "error", "-y", "-i", dst,
                         "-vf", "crop=%d:%d:%d:%d" % (w, h, x, y), grid],
                        timeout=60, cwd=os.path.dirname(dst), max_stdout=1 << 16, max_stderr=64 << 10)
                    entry["grid"] = {"file": os.path.relpath(grid, project), "size": _png_size(grid),
                                     "crop": [w, h, x, y]}
                    if rc != 0 or tuple(entry["grid"]["size"] or ()) != (w, h):
                        entry["error"] = "grid crop failed: %s" % err.decode("utf-8", "replace")[-200:]
                        ok = False
                report.append(entry)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return {"ok": ok, "covers": report}


def _png_size(path: str) -> Optional[List[int]]:
    """Width and height from the PNG header (stdlib only)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
    except OSError:
        return None
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return [int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")]
