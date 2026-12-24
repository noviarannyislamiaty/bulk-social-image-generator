"""Run both templates over the full synthetic catalogue, keep a small sample of
outputs in outputs/, and write measured numbers + a chart to docs/."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from socialgen.batch import run_batch  # noqa: E402
from socialgen.data import load_rows  # noqa: E402
from socialgen.fonts import font_source  # noqa: E402
from socialgen.template import load_template  # noqa: E402

KEEP = ["ck-001_post.png", "ck-001_story.png", "ck-001_link.png", "ck-004_post.png", "ck-008_post.png"]
SEASONAL_KEEP = ["ck-001_story.png", "ck-001_post.png"]


def main():
    rows = load_rows(ROOT / "data" / "products.csv")
    results = {"font": font_source(True), "rows": len(rows)}
    out_root = ROOT / "outputs"
    if out_root.exists():
        shutil.rmtree(out_root)
    for name, keep in (("promo", KEEP), ("seasonal", SEASONAL_KEEP)):
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.perf_counter()
            rep = run_batch(load_template(ROOT / "templates" / f"{name}.json"), rows, tmp, base_dir=ROOT / "data")
            wall = time.perf_counter() - t0
            dst = out_root / name
            (dst / "images").mkdir(parents=True)
            for f in ("report.json", "issues.csv", "captions.csv", "contact_sheet.png"):
                shutil.copy(Path(tmp) / f, dst / f)
            for f in keep:
                shutil.copy(Path(tmp) / "images" / f, dst / "images" / f)
            s = rep["summary"]
            results[name] = {k: s[k] for k in ("images", "images_with_errors", "issues_by_code",
                                               "issues_by_level", "mean_render_ms")}
            results[name]["wall_seconds"] = round(wall, 2)
            results[name]["contrast_failing_rows"] = sorted({i["row_id"] for i in rep["issues"]
                                                             if i["code"] == "LOW_CONTRAST"})
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "demo_results.json").write_text(json.dumps(results, indent=2))
    chart(results)
    print(json.dumps(results, indent=2))


def chart(results):
    codes = sorted({c for n in ("promo", "seasonal") for c in results[n]["issues_by_code"]})
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharex=True)
    for ax, name in zip(axes, ("promo", "seasonal")):
        vals = [results[name]["issues_by_code"].get(c, 0) for c in codes]
        bars = ax.barh(codes, vals, color="#257de0", height=0.55)
        for b, v in zip(bars, vals):
            ax.text(b.get_width() + 0.3, b.get_y() + b.get_height() / 2, str(v), va="center",
                    fontsize=10, color="#191919")
        ax.set_title(f"{name}.json - {results[name]['images']} images", fontsize=11, color="#191919", loc="left")
        ax.invert_yaxis()
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.spines["left"].set_color("#999999")
        ax.spines["bottom"].set_color("#999999")
        ax.tick_params(colors="#666666")
        ax.grid(axis="x", color="#e6e6e6")
        ax.set_axisbelow(True)
    axes[0].set_xlabel("issues found", color="#666666")
    axes[1].set_xlabel("issues found", color="#666666")
    fig.suptitle("Validation report: issues per template (21 synthetic products x 3 sizes)",
                 fontsize=12, color="#191919", x=0.02, ha="left")
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "validation_issues.png", dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    main()
