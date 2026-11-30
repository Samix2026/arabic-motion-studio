"""Arabic typography and animated text safety checks (stdlib only, read-only).

Backward-compatible wrapper. The implementation lives in review/text_safety.py
(moved there so production QA can reuse it). Existing callers and tests keep
using this module's names.

Usage:  python3 design/text_safety.py <project_dir> [--video renders/video.mp4]
                                       [--step 0.5] [--no-frames]
Prints JSON. Never writes to the project.
"""

from __future__ import annotations

import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from review import text_safety as _impl  # noqa: E402
from review.text_safety import (  # noqa: E402,F401  (re-exported public API)
    CHROME_BOTTOM, CHROME_TOP, DEFAULT_MARGIN_PX_1920, ERROR, INK_LUMA, WARNING,
    check_project, effective_styles, frame_findings, ink_bounds, margin_violations,
    parse_html, scene_boundaries, static_findings,
)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Arabic text safety checks (read-only)")
    ap.add_argument("project")
    ap.add_argument("--video")
    ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--no-frames", action="store_true")
    a = ap.parse_args(argv)
    res = check_project(a.project, a.video, step=a.step, frames=not a.no_frames)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
