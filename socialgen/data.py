"""Load product rows from CSV or JSON and add derived fields."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd


def _clean(v):
    if isinstance(v, float) and math.isnan(v):
        return ""
    if hasattr(v, "item"):  # numpy scalar
        return v.item()
    return v


def enrich(row: dict) -> dict:
    """Add discount_pct, price_label, old_price_label when prices exist."""
    out = dict(row)
    try:
        price = float(out.get("price"))
    except (TypeError, ValueError):
        price = None
    try:
        old = float(out.get("old_price"))
    except (TypeError, ValueError):
        old = None
    if price is not None:
        out["price_label"] = f"${price:.2f}"
    if old is not None and price is not None and old > price > 0:
        out["discount_pct"] = int(round((old - price) / old * 100))
        out["old_price_label"] = f"${old:.2f}"
        out["discount_label"] = f"-{out['discount_pct']}%"
    else:
        out.setdefault("discount_pct", 0)
        out.setdefault("discount_label", "")
    return out


def load_rows(path) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("rows", [])
        if not isinstance(data, list):
            raise ValueError("JSON rows must be a list or {'rows': [...]} ")
        rows = data
    elif p.suffix.lower() in (".csv", ".tsv"):
        df = pd.read_csv(p, sep="\t" if p.suffix.lower() == ".tsv" else ",", dtype=str, keep_default_na=False)
        rows = df.to_dict(orient="records")
    else:
        raise ValueError(f"unsupported data file: {p.suffix}")
    return [enrich({k: _clean(v) for k, v in r.items()}) for r in rows]
