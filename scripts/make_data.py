"""Generate the synthetic product catalogue and product illustrations for the
fictional client "Crumb & Kettle Bakehouse" (seeded, reproducible)."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

CATS = {
    "bread": ["Country Sourdough", "Seeded Rye Loaf", "Olive & Rosemary Focaccia", "Honey Oat Bloomer", "Spelt Batard"],
    "pastry": ["Butter Croissant", "Almond Croissant", "Pain au Chocolat", "Cardamom Knot", "Raspberry Danish"],
    "cake": ["Lemon Drizzle Slice", "Carrot Cake", "Dark Chocolate Torte", "Pistachio Loaf Cake"],
    "cookie": ["Brown Butter Cookie", "Oat & Raisin Cookie", "Double Choc Cookie", "Ginger Snap Trio"],
    "seasonal": ["Spiced Pear Galette", "Winter Stollen", "Cinnamon Bun Wreath"],
}
TAGLINES = ["Baked before sunrise", "Small batch, big flavour", "Made with stone-ground flour",
            "Only at Crumb & Kettle", "Warm from our ovens", "Hand-shaped every morning"]
ACCENTS = ["#7A3E1D", "#2F4B3A", "#8C2F39", "#E8C468"]  # last one is a deliberately weak accent
COLORS = {"bread": (196, 140, 82), "pastry": (226, 172, 88), "cake": (150, 92, 70),
          "cookie": (170, 116, 64), "seasonal": (180, 70, 60)}


def draw_product(cat: str, path: Path, seed: int, out_size: int = 480) -> None:
    size = 360  # drawn at 2x scale below, then downsampled for anti-aliasing
    rnd = random.Random(seed)
    k = 2
    img = Image.new("RGB", (size * k, size * k), (250, 244, 232))
    raw = ImageDraw.Draw(img)

    class _D:  # scale every coordinate by k
        def __getattr__(self, name):
            fn = getattr(raw, name)

            def call(xy, **kw):
                if "width" in kw:
                    kw["width"] *= k
                if "radius" in kw:
                    kw["radius"] *= k
                if isinstance(xy, list):
                    xy = [(a * k, b * k) for a, b in xy]
                else:
                    xy = tuple(v * k for v in xy)
                return fn(xy, **kw)
            return call
    d = _D()
    base = COLORS[cat]
    shade = tuple(max(0, c - 40) for c in base)
    d.ellipse((30, size - 90, size - 30, size - 40), fill=(225, 214, 196))  # plate shadow
    if cat == "bread":
        d.rounded_rectangle((50, 120, size - 50, size - 80), radius=90, fill=base)
        for i in range(3):
            x = 110 + i * 60
            d.line((x, 150, x + 40, 230), fill=shade, width=10)
    elif cat == "pastry":
        for i in range(5):
            r = 120 - i * 18
            d.ellipse((size / 2 - r, 180 - r / 2, size / 2 + r, 180 + r / 2 + 40), fill=tuple(min(255, c + i * 6) for c in base))
    elif cat == "cake":
        d.polygon([(60, size - 90), (size - 60, size - 90), (size - 60, 170), (60, 120)], fill=base)
        d.polygon([(60, 120), (size - 60, 170), (size - 60, 150), (60, 100)], fill=(250, 250, 245))
    elif cat == "cookie":
        d.ellipse((70, 90, size - 70, size - 90), fill=base)
        for _ in range(9):
            x, y = rnd.randint(110, size - 110), rnd.randint(130, size - 130)
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(70, 40, 25))
    else:
        d.ellipse((60, 90, size - 60, size - 90), fill=base)
        d.ellipse((120, 150, size - 120, size - 150), fill=(250, 240, 220))
    img.resize((out_size, out_size), Image.LANCZOS).save(path, optimize=True)


def make(out_dir: Path, seed: int = 42) -> pd.DataFrame:
    rnd = random.Random(seed)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    for i, cat in enumerate(COLORS):
        draw_product(cat, img_dir / f"{cat}.png", seed + i)
    rows = []
    n = 0
    for cat, names in CATS.items():
        for name in names:
            n += 1
            price = round(rnd.uniform(2.5, 9.5) if cat != "cake" else rnd.uniform(4.0, 28.0), 2)
            on_sale = rnd.random() < 0.4
            old = round(price / rnd.uniform(0.65, 0.9), 2) if on_sale else ""
            rows.append({
                "id": f"CK-{n:03d}", "name": name, "category": cat,
                "price": f"{price:.2f}", "old_price": f"{old:.2f}" if old != "" else "",
                "tagline": rnd.choice(TAGLINES), "accent": rnd.choice(ACCENTS),
                "image": f"images/{cat}.png", "branch_count": 14,
            })
    # deliberate edge cases for the validation report
    rows[3]["name"] = ("Extra Large Honey Oat Bloomer With Toasted Sunflower, Pumpkin, Flax And "
                       "Poppy Seeds Topped With Wildflower Honey Glaze And Sea Salt Flakes Family Size Edition")
    rows[7]["image"] = "images/missing_photo.png"
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "products.csv", index=False)
    (out_dir / "products.json").write_text(json.dumps({"rows": rows}, indent=2), encoding="utf-8")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data"))
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    df = make(Path(a.out), a.seed)
    print(f"wrote {len(df)} rows to {a.out}")
