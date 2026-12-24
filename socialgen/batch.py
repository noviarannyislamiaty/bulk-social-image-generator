"""Batch run: rows x sizes -> PNG files, validation report, contact sheet."""
from __future__ import annotations

import csv
import json
import re
import time
from collections import Counter
from pathlib import Path

from .captions import get_captioner
from .colors import palette_contrast_matrix
from .contact import contact_sheet
from .render import Renderer
from .sizes import get_size


def slugify(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(s)).strip("-").lower()
    return s or "row"


def run_batch(template: dict, rows: list[dict], out_dir, sizes=("post", "story", "link"),
              base_dir=".", caption_mode: str | None = "offline", sheet: bool = True,
              limit: int | None = None) -> dict:
    out = Path(out_dir)
    (out / "images").mkdir(parents=True, exist_ok=True)
    for s in sizes:
        get_size(s)  # validate early
    renderer = Renderer(template, base_dir)
    captioner = get_captioner(caption_mode) if caption_mode else None
    rows = rows[:limit] if limit else rows
    issues, files, thumbs, captions, flagged = [], [], [], [], set()
    timings = []
    for idx, row in enumerate(rows):
        rid = str(row.get("id") or row.get("sku") or idx)
        for s in sizes:
            t0 = time.perf_counter()
            res = renderer.render(row, s)
            timings.append(time.perf_counter() - t0)
            name = f"{slugify(rid)}_{s}.png"
            res.image.save(out / "images" / name, optimize=True)
            files.append(name)
            issues.extend(i.to_dict() for i in res.issues)
            label = f"{rid} · {s}"
            if any(i.level in ("error", "warning") for i in res.issues):
                flagged.add(label)
            thumbs.append((label, res.image))
        if captioner:
            captions.append({"id": rid, "caption": captioner(row)})
    if sheet and thumbs:
        contact_sheet(thumbs, cols=len(sizes) * 2, flagged=flagged).save(out / "contact_sheet.png", optimize=True)
    by_code = Counter(i["code"] for i in issues)
    by_level = Counter(i["level"] for i in issues)
    summary = {
        "template": template.get("name", "unnamed"),
        "rows": len(rows),
        "sizes": list(sizes),
        "images": len(files),
        "images_with_errors": len({(i["row_id"], i["size"]) for i in issues if i["level"] == "error"}),
        "issues_by_code": dict(sorted(by_code.items())),
        "issues_by_level": dict(sorted(by_level.items())),
        "mean_render_ms": round(1000 * sum(timings) / len(timings), 1) if timings else 0.0,
        "palette_contrast": palette_contrast_matrix(template.get("palette", {})),
    }
    report = {"summary": summary, "issues": issues, "files": files}
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    with open(out / "issues.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["row_id", "size", "level", "code", "layer", "message"])
        w.writeheader()
        for i in issues:
            w.writerow({k: i[k] for k in w.fieldnames})
    if captions:
        with open(out / "captions.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id", "caption"])
            w.writeheader()
            w.writerows(captions)
    return report
