"""Command line interface.

    python -m socialgen render --template templates/promo.json --data data/products.csv --out outputs/demo
    python -m socialgen validate --template templates/promo.json --data data/products.csv
    python -m socialgen palette --template templates/promo.json
    python -m socialgen fonts
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .batch import run_batch
from .colors import palette_contrast_matrix
from .data import load_rows
from .fonts import font_source
from .template import TemplateError, load_template


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="socialgen", description="Bulk social image generator")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="render all rows x sizes")
    for sp in (r, sub.add_parser("validate", help="render in memory and print the issue summary")):
        sp.add_argument("--template", required=True)
        sp.add_argument("--data", required=True)
        sp.add_argument("--sizes", default="post,story,link")
        sp.add_argument("--base-dir", default=None, help="folder for image paths (default: data file folder)")
        sp.add_argument("--limit", type=int, default=None)
    r.add_argument("--out", required=True)
    r.add_argument("--captions", choices=["offline", "llm", "none"], default="offline")
    r.add_argument("--no-sheet", action="store_true")
    r.add_argument("--fail-on-error", action="store_true", help="exit 2 if any error-level issue")
    pal = sub.add_parser("palette", help="print the brand palette contrast matrix")
    pal.add_argument("--template", required=True)
    sub.add_parser("fonts", help="show which font files are used")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "fonts":
            print(json.dumps({"regular": font_source(False), "bold": font_source(True)}, indent=2))
            return 0
        tpl = load_template(args.template)
        if args.cmd == "palette":
            for p in palette_contrast_matrix(tpl.get("palette", {})):
                verdict = "AA" if p["aa_normal"] else ("AA-large" if p["aa_large"] else "FAIL")
                print(f"{p['a']:>10} vs {p['b']:<10} {p['ratio']:>5.2f}:1  {verdict}")
            return 0
        rows = load_rows(args.data)
        sizes = [s.strip() for s in args.sizes.split(",") if s.strip()]
        base = args.base_dir or str(Path(args.data).resolve().parent)
        if args.cmd == "validate":
            with tempfile.TemporaryDirectory() as tmp:
                rep = run_batch(tpl, rows, tmp, sizes, base, caption_mode=None, sheet=False, limit=args.limit)
            print(json.dumps(rep["summary"]["issues_by_code"] | {"images": rep["summary"]["images"]}, indent=2))
            return 2 if rep["summary"]["images_with_errors"] else 0
        cap = None if args.captions == "none" else args.captions
        rep = run_batch(tpl, rows, args.out, sizes, base, caption_mode=cap, sheet=not args.no_sheet, limit=args.limit)
        s = rep["summary"]
        print(f"rendered {s['images']} images for {s['rows']} rows into {args.out}")
        print(f"issues: {s['issues_by_code'] or 'none'}; images with errors: {s['images_with_errors']}")
        print(f"mean render time: {s['mean_render_ms']} ms/image")
        if args.fail_on_error and s["images_with_errors"]:
            return 2
        return 0
    except (TemplateError, FileNotFoundError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
