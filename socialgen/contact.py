"""Contact sheet: thumbnails of all outputs in a labelled grid."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from .fonts import load_font


def contact_sheet(items: list[tuple[str, Image.Image]], thumb: int = 240, cols: int = 6,
                  pad: int = 16, label_h: int = 28, bg=(245, 242, 236), flagged: set[str] | None = None) -> Image.Image:
    """items = [(label, image)]. Thumbnails keep aspect inside thumb x thumb.
    Labels in `flagged` get a red frame (validation issues)."""
    flagged = flagged or set()
    n = max(1, len(items))
    cols = max(1, min(cols, n))
    rows = math.ceil(n / cols)
    W = cols * (thumb + pad) + pad
    H = rows * (thumb + label_h + pad) + pad
    sheet = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(sheet)
    font = load_font(13)
    for i, (label, img) in enumerate(items):
        r, c = divmod(i, cols)
        x0 = pad + c * (thumb + pad)
        y0 = pad + r * (thumb + label_h + pad)
        t = img.copy()
        t.thumbnail((thumb, thumb))
        ox, oy = x0 + (thumb - t.width) // 2, y0 + (thumb - t.height) // 2
        sheet.paste(t, (ox, oy))
        color = (215, 38, 61) if label in flagged else (180, 175, 165)
        d.rectangle((ox - 2, oy - 2, ox + t.width + 1, oy + t.height + 1), outline=color, width=3 if label in flagged else 1)
        txt = label if len(label) <= 34 else label[:33] + "…"
        d.text((x0, y0 + thumb + 6), txt, fill=(60, 55, 50), font=font)
    return sheet
