"""CLI for visual styles (styles/<slug>/).

Usage:
  python3 styles/cli.py list
  python3 styles/cli.py check  <project_dir | style-slug>
  python3 styles/cli.py init   <style-slug> videos/<slug>

`check` prints JSON and exits 1 on any ERROR: arithmetic (spreadsheet-ar),
source, licence and data-bound numbers (datastory-ar), phone readability, the
hook at frame 0, the composition contract, and an unmodified engine.
`init` copies the style's starter into an empty project folder.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from styles import check  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="styles/cli.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    c = sub.add_parser("check")
    c.add_argument("target")
    i = sub.add_parser("init")
    i.add_argument("style")
    i.add_argument("dest")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        out = [{k: v for k, v in s.items() if k in ("slug", "name_ar", "name_en", "uses", "needs")}
               for s in check.registry().values()]
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "check":
        rep = check.check_project(a.target) if os.path.isdir(a.target) else check.check_style(a.target)
        print(json.dumps({"ok": not rep.errors, "items": rep.items}, ensure_ascii=False, indent=2))
        return 1 if rep.errors else 0
    try:
        dest = check.init_project(a.style, a.dest)
    except KeyError:
        print("unknown style: %s" % a.style, file=sys.stderr)
        return 2
    except FileExistsError:
        print("destination is not empty: %s" % a.dest, file=sys.stderr)
        return 2
    print(json.dumps({"ok": True, "project": dest, "next": "python3 styles/cli.py check %s" % dest}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
