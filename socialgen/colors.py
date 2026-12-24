"""Color parsing, WCAG 2.x contrast math and gradient helpers."""
from __future__ import annotations

import re
from typing import Iterable, Sequence

RGB = tuple[int, int, int]

_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

NAMED = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "transparent": (0, 0, 0),
}


class ColorError(ValueError):
    """Raised for colors that cannot be parsed."""


def parse_color(value, palette: dict | None = None) -> RGB:
    """Parse '#RRGGBB', '#RGB', '#RRGGBBAA', a named color, an RGB list or a
    palette reference like '@primary'."""
    if isinstance(value, (list, tuple)):
        if len(value) < 3:
            raise ColorError(f"RGB sequence needs 3 items: {value!r}")
        r, g, b = (int(v) for v in value[:3])
        for c in (r, g, b):
            if not 0 <= c <= 255:
                raise ColorError(f"channel out of range: {value!r}")
        return (r, g, b)
    if not isinstance(value, str):
        raise ColorError(f"unsupported color type: {type(value).__name__}")
    s = value.strip()
    if s.startswith("@"):
        if not palette or s[1:] not in palette:
            raise ColorError(f"unknown palette color: {s}")
        return parse_color(palette[s[1:]], None)
    if s.lower() in NAMED:
        return NAMED[s.lower()]
    m = _HEX.match(s)
    if not m:
        raise ColorError(f"cannot parse color: {value!r}")
    h = m.group(1)
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def to_hex(rgb: Sequence[int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*[int(c) for c in rgb[:3]])


def _channel(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: Sequence[int]) -> float:
    """WCAG 2.x relative luminance in [0, 1]."""
    r, g, b = (_channel(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: Sequence[int], b: Sequence[int]) -> float:
    """WCAG contrast ratio in [1, 21]."""
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def required_ratio(font_px: float, bold: bool = False, level: str = "AA") -> float:
    """Minimum contrast for text. Large text = >=24px regular or >=18.66px bold
    (18pt / 14pt at 96 dpi)."""
    large = font_px >= 24 or (bold and font_px >= 18.66)
    if level.upper() == "AAA":
        return 4.5 if large else 7.0
    return 3.0 if large else 4.5


def passes(fg, bg, font_px: float = 16, bold: bool = False, level: str = "AA") -> bool:
    return contrast_ratio(fg, bg) >= required_ratio(font_px, bold, level)


def best_text_color(bg: Sequence[int], candidates: Iterable[Sequence[int]] | None = None) -> RGB:
    """Pick the candidate with the highest contrast against bg."""
    cands = list(candidates) if candidates is not None else [(0, 0, 0), (255, 255, 255)]
    if not cands:
        raise ValueError("no candidates")
    best = max(cands, key=lambda c: contrast_ratio(c, bg))
    return tuple(int(v) for v in best[:3])  # type: ignore[return-value]


def lerp_color(a: Sequence[int], b: Sequence[int], t: float) -> RGB:
    t = min(1.0, max(0.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def palette_contrast_matrix(palette: dict) -> list[dict]:
    """All unordered pairs of palette colors with their contrast ratio and
    AA verdicts for normal and large text."""
    names = sorted(palette)
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ca, cb = parse_color(palette[a]), parse_color(palette[b])
            r = contrast_ratio(ca, cb)
            out.append({
                "a": a, "b": b, "ratio": round(r, 2),
                "aa_normal": r >= 4.5, "aa_large": r >= 3.0, "aaa_normal": r >= 7.0,
            })
    return out
