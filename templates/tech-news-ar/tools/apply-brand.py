#!/usr/bin/env python3
"""Apply a brand profile's tokens to a tech-news-ar composition.

Usage:
  python3 tools/apply-brand.py <brand.json> <index.html> [meta.json] [--as publisher]

- Replaces the CSS custom-property block between the
  /* brand:start ... */ and /* brand:end */ markers in index.html.
- Sets "brand" and "brandCompany" in meta.json (default: meta.json next to
  index.html, if it exists).
- `darkVariant` (optional) adds --brand-dark-<key> properties.
- `--as publisher` applies the profile as the publisher layer instead: it writes
  --pub-* properties between /* publisher:start ... */ and /* publisher:end */ and
  sets "publisher" / "publisherCompany" in meta.json, leaving "brand" untouched,
  so a third-party subject brand and the publisher identity coexist.

Standard library only. This is a plain JSON -> CSS text transform, not a
styling framework.
"""
import json
import os
import re
import sys

ROLES = {  # role -> (CSS prefix, start marker, end marker, meta key)
    "brand": ("brand", "/* brand:start", "/* brand:end */", "brand"),
    "publisher": ("pub", "/* publisher:start", "/* publisher:end */", "publisher"),
}
KEY_RE = re.compile(r"(?<!^)(?=[A-Z])")


def kebab(name: str) -> str:
    return KEY_RE.sub("-", name).lower()


def build_block(tokens: dict, prefix: str = "brand") -> str:
    return "\n".join(f"  --{prefix}-{kebab(k)}: {v};" for k, v in tokens.items())


def main() -> int:
    args = sys.argv[1:]
    role = "brand"
    if "--as" in args:
        i = args.index("--as")
        role = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    if len(args) < 2 or role not in ROLES:
        print(__doc__)
        return 2
    prefix, start, end, meta_key = ROLES[role]
    brand_path, html_path = args[0], args[1]
    meta_path = args[2] if len(args) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(html_path)), "meta.json"
    )

    brand = json.load(open(brand_path, encoding="utf-8"))
    for field in ("id", "company", "tokens"):
        if field not in brand:
            print(f"FAIL: {brand_path} missing '{field}'")
            return 1
    block = build_block(brand["tokens"], prefix)
    # darkVariant (optional) → --<prefix>-dark-<key>, for dark scenes in the same identity
    if brand.get("darkVariant"):
        block += "\n" + build_block({"dark" + k[:1].upper() + k[1:]: v
                                     for k, v in brand["darkVariant"].items()}, prefix)
    # identity.palette (optional) → --<prefix>-palette-1..n, so every brand colour is usable in scenes
    for i, colour in enumerate((brand.get("identity") or {}).get("palette") or [], 1):
        block += f"\n  --{prefix}-palette-{i}: {colour};"

    html = open(html_path, encoding="utf-8").read()
    pattern = re.compile(
        r"(" + re.escape(start) + r"[^\n]*\n)(.*?)(\n\s*" + re.escape(end) + r")",
        re.S,
    )
    if not pattern.search(html):
        print(f"FAIL: {role} markers not found in {html_path}")
        return 1
    updated = pattern.sub(lambda m: m.group(1) + block + m.group(3), html, count=1)
    open(html_path, "w", encoding="utf-8").write(updated)

    if os.path.isfile(meta_path):
        meta = json.load(open(meta_path, encoding="utf-8"))
        meta[meta_key] = brand["id"]
        meta[meta_key + "Company"] = brand["company"]
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print(f"meta: {meta_path} -> {meta_key}={brand['id']}")

    print(f"OK: applied '{brand['id']}' as {role} ({len(brand['tokens'])} tokens) to {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
