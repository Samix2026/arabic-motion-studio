"""Publisher identity profiles for social-short videos.

A publisher is the account that posts the video (its handle, font, logos), as
opposed to the subject brand a video talks about. Each publisher lives in one
folder, so a private identity can sit next to the repository without touching
its code:

  assets/brand/<id>/
    brand.json     brand profile (templates/tech-news-ar/brands/ schema) with
                   "role": "publisher", logoRules.handle, typography.arabic and a
                   "publisherChecks" block (below)
    SHA256SUMS     sha256 of every logo and font file the videos may use
    logo/, fonts/  the verified files
    SOURCES.md     where the files come from, and their licences

publisherChecks (every key optional; defaults below):
  logoKinds        file-name prefixes that identify a logo kind, most specific first
  logoMin          {kind: ["width"|"height", px at 1080 wide]}
  markShare        {"<kind><ext>": share of the file height that is the mark, or null
                    when the kind has no clear-space rule (an avatar field)}
  clearSpaceU      clear space unit as a share of the mark height
  colorVariantMinBg, whiteVariantMaxBg   field luma limits for the -white variant rule

The repository ships one neutral profile, example-publisher. Other folders under
assets/brand/ are ignored by git (see .gitignore), so a personal identity is never
published by accident.

stdlib only.
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Optional

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAND_ROOT = os.path.join(_ROOT, "assets", "brand")
EXAMPLE = "example-publisher"
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

DEFAULT_CHECKS = {
    "logoKinds": ["lockup-horizontal", "lockup-stacked", "avatar", "mark"],
    "logoMin": {"mark": ["height", 67], "lockup-horizontal": ["width", 333],
                "lockup-stacked": ["width", 266], "avatar": ["height", 67]},
    "markShare": {"mark.svg": 1.0, "mark.png": 0.64, "lockup-horizontal.png": 1.0,
                  "lockup-stacked.png": 0.5, "avatar.png": None},
    "clearSpaceU": 0.2,
    "colorVariantMinBg": 179,
    "whiteVariantMaxBg": 110,
}


def folder(publisher_id: str) -> str:
    return os.path.join(BRAND_ROOT, publisher_id)


def load(publisher_id: Optional[str]) -> Optional[Dict]:
    """The publisher profile with checks resolved, or None when the id has no profile.

    Returned keys: id, company, handle, font, dir, checks, profile (the raw brand.json)."""
    if not isinstance(publisher_id, str) or not _ID.match(publisher_id):
        return None
    path = os.path.join(folder(publisher_id), "brand.json")
    try:
        with open(path, encoding="utf-8") as fh:
            profile = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(profile, dict) or profile.get("role") != "publisher" or profile.get("id") != publisher_id:
        return None
    checks = dict(DEFAULT_CHECKS)
    checks.update(profile.get("publisherChecks") or {})
    return {
        "id": publisher_id,
        "company": profile.get("company"),
        "handle": ((profile.get("logoRules") or {}).get("handle") or "").strip() or None,
        "font": ((profile.get("typography") or {}).get("arabic") or "").strip() or None,
        "dir": folder(publisher_id),
        "checks": checks,
        "profile": profile,
    }


def of_meta(meta: Optional[Dict]) -> Optional[Dict]:
    return load((meta or {}).get("publisher")) if isinstance(meta, dict) else None


def available() -> list:
    try:
        names = sorted(os.listdir(BRAND_ROOT))
    except OSError:
        return []
    return [n for n in names if load(n) is not None]


def verified_hashes(pub: Dict) -> Dict[str, str]:
    """{sha256: path relative to the publisher folder} from its SHA256SUMS (empty when absent)."""
    out: Dict[str, str] = {}
    try:
        with open(os.path.join(pub["dir"], "SHA256SUMS"), encoding="utf-8") as fh:
            for line in fh:
                parts = line.split(None, 1)
                if len(parts) == 2:
                    out[parts[0]] = os.path.normpath(parts[1].strip().lstrip("*"))
    except OSError:
        pass
    return out
