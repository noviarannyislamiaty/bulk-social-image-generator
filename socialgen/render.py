"""Render one template + one data row at one output size."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .colors import best_text_color, contrast_ratio, parse_color, required_ratio, to_hex
from .sizes import SizePreset, box_inside, get_size
from .template import layer_id, missing_variables, resolve_for_size, substitute
from .textfit import fit_text

REFERENCE = 1080  # template font sizes are authored for a 1080px short side


@dataclass
class Issue:
    level: str  # "error" | "warning" | "info"
    code: str
    message: str
    layer: str = ""
    size: str = ""
    row_id: str = ""

    def to_dict(self):
        return asdict(self)


@dataclass
class RenderResult:
    image: Image.Image
    size: str
    row_id: str
    issues: list[Issue] = field(default_factory=list)
    layers: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.level == "error" for i in self.issues)


def px_box(box, preset: SizePreset) -> tuple[int, int, int, int]:
    x, y, w, h = box
    W, H = preset.width, preset.height
    return (int(round(x * W)), int(round(y * H)), int(round((x + w) * W)), int(round((y + h) * H)))


def is_truthy(v) -> bool:
    if v is None:
        return False
    if isinstance(v, float) and math.isnan(v):
        return False
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "no", "none", "nan")
    return bool(v)


def gradient(size: tuple[int, int], c1, c2, angle: float = 90.0) -> Image.Image:
    """Linear gradient; angle 0 = left->right, 90 = top->bottom."""
    W, H = size
    a = math.radians(angle)
    xs = np.linspace(0, 1, W)[None, :]
    ys = np.linspace(0, 1, H)[:, None]
    t = xs * math.cos(a) + ys * math.sin(a)
    t = (t - t.min()) / (t.max() - t.min() or 1)
    c1, c2 = np.array(c1, float), np.array(c2, float)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype("uint8"), "RGB")


def measured_contrast(canvas: Image.Image, box, fg) -> tuple[float, tuple[int, int, int]]:
    """5th-percentile contrast of fg against the pixels under box (robust
    worst case), plus the median background color."""
    l, t, r, b = [int(v) for v in box]
    l, t = max(0, l), max(0, t)
    r, b = min(canvas.width, max(r, l + 1)), min(canvas.height, max(b, t + 1))
    region = np.asarray(canvas.convert("RGB").crop((l, t, r, b)), dtype=float).reshape(-1, 3)
    if len(region) > 20000:
        region = region[:: len(region) // 20000 + 1]
    c = region / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lum = lin @ np.array([0.2126, 0.7152, 0.0722])
    from .colors import relative_luminance
    lf = relative_luminance(fg)
    ratios = (np.maximum(lum, lf) + 0.05) / (np.minimum(lum, lf) + 0.05)
    med = tuple(int(v) for v in np.median(region, axis=0))
    return float(np.percentile(ratios, 5)), med


class Renderer:
    def __init__(self, template: dict, base_dir: str | Path = "."):
        self.template = template
        self.base_dir = Path(base_dir)
        self.palette = template.get("palette", {})

    def color(self, value, row):
        if isinstance(value, str) and "{" in value:
            value = substitute(value, row)
        return parse_color(value, self.palette)

    # ------------------------------------------------------------------ main
    def render(self, row: dict, size: str | SizePreset = "post") -> RenderResult:
        preset = get_size(size) if isinstance(size, str) else size
        tpl = resolve_for_size(self.template, preset.name)
        row_id = str(row.get("id", row.get("sku", "")))
        res = RenderResult(Image.new("RGBA", (preset.width, preset.height)), preset.name, row_id)

        def issue(level, code, msg, layer=""):
            res.issues.append(Issue(level, code, msg, layer, preset.name, row_id))

        for var in sorted(missing_variables(tpl, row)):
            issue("warning", "MISSING_VARIABLE", f"row has no value for '{{{var}}}'")

        canvas = self._background(tpl, preset, row).convert("RGBA")
        scale = min(preset.width, preset.height) / REFERENCE
        for i, layer in enumerate(tpl["layers"]):
            lid = layer_id(layer, i)
            cond = layer.get("show_if")
            if cond and not is_truthy(row.get(cond)):
                res.layers.append({"id": lid, "type": layer["type"], "skipped": True})
                continue
            box = px_box(layer["box"], preset)
            meta = {"id": lid, "type": layer["type"], "box": box, "skipped": False}
            if layer["type"] in ("text", "badge") or layer.get("check_safe"):
                if not box_inside(box, preset.safe_box):
                    issue("warning", "OUTSIDE_SAFE_AREA",
                          f"box {box} leaves safe area {preset.safe_box}", lid)
            t = layer["type"]
            if t in ("rect", "ellipse"):
                canvas = self._shape(canvas, layer, box, row)
            elif t == "image":
                canvas = self._image(canvas, layer, box, row, issue, lid)
            elif t == "text":
                self._text(canvas, layer, box, row, scale, issue, lid, meta)
            elif t == "badge":
                canvas = self._badge(canvas, layer, box, row, scale, issue, lid, meta)
            res.layers.append(meta)
        res.image = canvas.convert("RGB")
        return res

    # ------------------------------------------------------------ painters
    def _background(self, tpl, preset, row):
        bg = tpl.get("background", {"type": "solid", "color": "#FFFFFF"})
        size = (preset.width, preset.height)
        if bg.get("type", "solid") == "gradient":
            return gradient(size, self.color(bg["from"], row), self.color(bg["to"], row), bg.get("angle", 90))
        return Image.new("RGB", size, self.color(bg.get("color", "#FFFFFF"), row))

    def _overlay(self, canvas, draw_fn, opacity=1.0):
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(layer))
        if opacity < 1.0:
            a = layer.getchannel("A").point(lambda v: int(v * opacity))
            layer.putalpha(a)
        return Image.alpha_composite(canvas, layer)

    def _shape(self, canvas, layer, box, row):
        fill = self.color(layer.get("fill", "#000000"), row)
        outline = self.color(layer["outline"], row) if "outline" in layer else None
        width = int(layer.get("outline_width", 0) or (4 if outline else 0))
        radius = int(layer.get("radius", 0) * min(box[2] - box[0], box[3] - box[1]))

        def draw(d):
            if layer["type"] == "ellipse":
                d.ellipse(box, fill=fill, outline=outline, width=width)
            else:
                d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
        return self._overlay(canvas, draw, float(layer.get("opacity", 1.0)))

    def _image(self, canvas, layer, box, row, issue, lid):
        src = substitute(layer.get("src", ""), row) if layer.get("src") else ""
        w, h = box[2] - box[0], box[3] - box[1]
        path = (self.base_dir / src) if src else None
        if path is not None and path.is_file():
            img = Image.open(path).convert("RGBA")
            if layer.get("fit", "cover") == "contain":
                img = ImageOps.contain(img, (w, h))
                tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                tile.paste(img, ((w - img.width) // 2, (h - img.height) // 2), img)
                img = tile
            else:
                img = ImageOps.fit(img, (w, h))
        else:
            if src or layer.get("required", True):
                issue("warning", "MISSING_IMAGE", f"image not found: '{src or '(empty)'}', placeholder drawn", lid)
            img = self._placeholder(w, h)
        radius = float(layer.get("radius", 0))
        if radius > 0:
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=int(radius * min(w, h)), fill=255)
            alpha = Image.composite(img.getchannel("A"), mask, mask) if img.mode == "RGBA" else mask
            img.putalpha(alpha)
        tmp = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        tmp.paste(img, box[:2], img)
        return Image.alpha_composite(canvas, tmp)

    @staticmethod
    def _placeholder(w, h):
        img = Image.new("RGBA", (w, h), (220, 220, 220, 255))
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, w - 1, h - 1), outline=(150, 150, 150), width=4)
        d.line((0, 0, w, h), fill=(170, 170, 170), width=3)
        d.line((0, h, w, 0), fill=(170, 170, 170), width=3)
        return img

    def _fit_and_draw(self, canvas, layer, box, text, scale, issue, lid, meta, fg, pad=0):
        l, t, r, b = box
        bw, bh = (r - l) - 2 * pad, (b - t) - 2 * pad
        bold = bool(layer.get("bold", False))
        max_s = max(1, int(round(layer.get("max_size", 96) * scale)))
        min_s = max(1, int(round(layer.get("min_size", 12) * scale)))
        fit = fit_text(text, bw, bh, max_s, min_s, bold, layer.get("spacing", 1.15), layer.get("max_lines"))
        meta.update({"font_px": fit.size, "lines": len(fit.lines), "overflow": fit.overflow})
        if fit.overflow:
            issue("error", "TEXT_OVERFLOW",
                  f"text does not fit at min size {min_s}px ({len(text)} chars)"
                  + ("; truncated with ellipsis" if fit.truncated else ""), lid)
        align = layer.get("align", "left")
        valign = layer.get("valign", "top")
        y0 = t + pad + {"top": 0, "middle": (bh - fit.height) / 2, "bottom": bh - fit.height}[valign]
        # contrast measured on the actual text block area before drawing
        block = (l + pad, int(y0), r - pad, int(y0 + fit.height))
        level = layer.get("contrast_level", "AA")
        need = required_ratio(fit.size, bold, level)
        ratio, med_bg = measured_contrast(canvas, block, fg)
        if ratio < need and layer.get("auto_contrast", False):
            cands = [parse_color(v) for v in self.palette.values()] + [(0, 0, 0), (255, 255, 255)]
            new = best_text_color(med_bg, cands)
            new_ratio, _ = measured_contrast(canvas, block, new)
            if new_ratio > ratio:
                issue("info", "CONTRAST_AUTOFIXED",
                      f"text color {to_hex(fg)} -> {to_hex(new)} ({ratio:.2f} -> {new_ratio:.2f})", lid)
                fg, ratio = new, new_ratio
        meta.update({"contrast": round(ratio, 2), "required": need, "color": to_hex(fg)})
        if ratio < need:
            issue("error" if layer.get("contrast_strict", True) else "warning", "LOW_CONTRAST",
                  f"contrast {ratio:.2f}:1 < {need}:1 ({level}, {fit.size}px) for {to_hex(fg)} on ~{to_hex(med_bg)}", lid)
        d = ImageDraw.Draw(canvas)
        y = y0
        for line in fit.lines:
            lw = d.textlength(line, font=fit.font)
            x = l + pad + {"left": 0, "center": (bw - lw) / 2, "right": bw - lw}[align]
            d.text((x, y), line, font=fit.font, fill=tuple(fg) + (255,))
            y += fit.line_h
        return fit

    def _text(self, canvas, layer, box, row, scale, issue, lid, meta):
        text = substitute(layer["text"], row)
        if layer.get("uppercase"):
            text = text.upper()
        fg = self.color(layer.get("color", "#000000"), row)
        self._fit_and_draw(canvas, layer, box, text, scale, issue, lid, meta, fg)

    def _badge(self, canvas, layer, box, row, scale, issue, lid, meta):
        fill = self.color(layer.get("fill", "#D7263D"), row)
        shape = layer.get("shape", "circle")

        def draw(d):
            if shape == "circle":
                d.ellipse(box, fill=fill)
            else:
                rad = (box[3] - box[1]) // 2
                d.rounded_rectangle(box, radius=rad, fill=fill)
        canvas = self._overlay(canvas, draw)
        text = substitute(layer["text"], row)
        fg = self.color(layer.get("text_color", "#FFFFFF"), row)
        w, h = box[2] - box[0], box[3] - box[1]
        pad = int(min(w, h) * (0.2 if shape == "circle" else 0.12))
        inner = dict(layer)
        inner.setdefault("align", "center")
        inner.setdefault("valign", "middle")
        inner.setdefault("bold", True)
        self._fit_and_draw(canvas, inner, box, text, scale, issue, lid, meta, fg, pad=pad)
        return canvas


def render(template: dict, row: dict, size="post", base_dir=".") -> RenderResult:
    return Renderer(template, base_dir).render(row, size)
