"""Word wrapping and auto-fit font sizing."""
from __future__ import annotations

from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from .fonts import load_font

_MEASURE = ImageDraw.Draw(Image.new("RGB", (1, 1)))


def text_width(text: str, font) -> float:
    return _MEASURE.textlength(text, font=font)


def line_height(font, spacing: float = 1.15) -> int:
    asc, desc = font.getmetrics()
    return max(1, int(round((asc + desc) * spacing)))


def wrap_text(text: str, font, max_width: float) -> list[str]:
    """Greedy word wrap honoring explicit newlines. Words longer than the line
    are hard-broken by characters."""
    lines: list[str] = []
    for para in str(text).split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for w in words:
            trial = w if not cur else cur + " " + w
            if text_width(trial, font) <= max_width:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            if text_width(w, font) <= max_width:
                cur = w
            else:  # hard-break a very long word
                piece = ""
                for ch in w:
                    if text_width(piece + ch, font) <= max_width or not piece:
                        piece += ch
                    else:
                        lines.append(piece)
                        piece = ch
                cur = piece
        lines.append(cur)
    return lines


@dataclass
class FitResult:
    size: int
    lines: list[str]
    width: float
    height: int
    line_h: int
    overflow: bool
    truncated: bool = False
    font: object = field(default=None, repr=False)


def _block(text, size, bold, max_w, spacing, max_lines):
    font = load_font(size, bold)
    lines = wrap_text(text, font, max_w)
    lh = line_height(font, spacing)
    w = max((text_width(l, font) for l in lines), default=0.0)
    h = lh * len(lines)
    words_fit = all(text_width(word, font) <= max_w for word in str(text).split())
    ok = w <= max_w and words_fit and (max_lines is None or len(lines) <= max_lines)
    return font, lines, lh, w, h, ok


def fit_text(text: str, box_w: float, box_h: float, max_size: int = 96, min_size: int = 12,
             bold: bool = False, spacing: float = 1.15, max_lines: int | None = None) -> FitResult:
    """Largest font size in [min_size, max_size] whose wrapped block fits the
    box without breaking any word mid-way. If even min_size overflows, the text is truncated with an ellipsis
    and overflow=True is reported."""
    if min_size > max_size:
        min_size, max_size = max_size, min_size
    lo, hi, best = min_size, max_size, None
    while lo <= hi:
        mid = (lo + hi) // 2
        font, lines, lh, w, h, ok = _block(text, mid, bold, box_w, spacing, max_lines)
        if ok and h <= box_h:
            best = FitResult(mid, lines, w, h, lh, False, False, font)
            lo = mid + 1
        else:
            hi = mid - 1
    if best is not None:
        return best
    font, lines, lh, w, h, _ = _block(text, min_size, bold, box_w, spacing, max_lines)
    allowed = max(1, int(box_h // lh))
    if max_lines is not None:
        allowed = min(allowed, max_lines)
    truncated = False
    if len(lines) > allowed:
        lines = lines[:allowed]
        last = lines[-1].rstrip()
        while last and text_width(last + "…", font) > box_w:
            last = last[:-1].rstrip()
        lines[-1] = last + "…"
        truncated = True
    w = max((text_width(l, font) for l in lines), default=0.0)
    return FitResult(min_size, lines, w, lh * len(lines), lh, True, truncated, font)
