"""Template spec loading, validation and variable substitution.

A template is JSON::

    {"name": "...", "palette": {"primary": "#..."},
     "background": {"type": "gradient", "from": "@cream", "to": "@sand", "angle": 90},
     "layers": [ {"type": "text", "box": [x, y, w, h], ...}, ... ],
     "overrides": {"story": {"layer_id": {"box": [...]}}}}

Boxes are fractions of the canvas (0..1) so one template serves every size.
"""
from __future__ import annotations

import copy
import json
import re
import string
from pathlib import Path

from .colors import ColorError, parse_color

LAYER_TYPES = {"rect", "ellipse", "text", "image", "badge"}
BG_TYPES = {"solid", "gradient"}
_VAR = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?:[:!][^{}]*)?\}")


class TemplateError(ValueError):
    pass


class _SafeDict(dict):
    def __missing__(self, key):  # leave unknown placeholders visible
        return "{" + key + "}"


def variables_in(text: str) -> set[str]:
    return set(_VAR.findall(str(text)))


def substitute(text: str, row: dict) -> str:
    """str.format-style substitution that tolerates missing keys and bad
    format specs (falls back to plain str())."""
    text = str(text)
    out = []
    for literal, field, spec, conv in string.Formatter().parse(text):
        out.append(literal)
        if field is None:
            continue
        if field not in row:
            out.append("{" + field + (":" + spec if spec else "") + "}")
            continue
        val = row[field]
        try:
            out.append(format(val, spec) if spec else str(val))
        except (ValueError, TypeError):
            try:
                out.append(format(float(val), spec))
            except (ValueError, TypeError):
                out.append(str(val))
    return "".join(out)


def missing_variables(template: dict, row: dict) -> set[str]:
    used: set[str] = set()
    for layer in template.get("layers", []):
        for key in ("text", "src"):
            if key in layer:
                used |= variables_in(layer[key])
    return {v for v in used if v not in row}


def _check_box(box, where):
    if not (isinstance(box, (list, tuple)) and len(box) == 4):
        raise TemplateError(f"{where}: box must be [x, y, w, h]")
    x, y, w, h = box
    if w <= 0 or h <= 0:
        raise TemplateError(f"{where}: box width/height must be > 0")
    if not all(-0.5 <= v <= 1.5 for v in (x, y)) or w > 2 or h > 2:
        raise TemplateError(f"{where}: box values must be canvas fractions")


def validate_template(tpl: dict) -> dict:
    if not isinstance(tpl, dict):
        raise TemplateError("template must be an object")
    if "layers" not in tpl or not isinstance(tpl["layers"], list):
        raise TemplateError("template needs a 'layers' list")
    palette = tpl.get("palette", {})
    for k, v in palette.items():
        try:
            parse_color(v)
        except ColorError as e:
            raise TemplateError(f"palette '{k}': {e}") from None
    bg = tpl.get("background", {"type": "solid", "color": "#FFFFFF"})
    if bg.get("type", "solid") not in BG_TYPES:
        raise TemplateError(f"background type must be one of {sorted(BG_TYPES)}")
    try:
        if bg.get("type", "solid") == "solid":
            parse_color(bg.get("color", "#FFFFFF"), palette)
        else:
            parse_color(bg["from"], palette)
            parse_color(bg["to"], palette)
    except (ColorError, KeyError) as e:
        raise TemplateError(f"background: {e}") from None
    ids = set()
    for i, layer in enumerate(tpl["layers"]):
        where = f"layer[{i}]"
        t = layer.get("type")
        if t not in LAYER_TYPES:
            raise TemplateError(f"{where}: type must be one of {sorted(LAYER_TYPES)}")
        lid = layer.get("id", f"{t}{i}")
        if lid in ids:
            raise TemplateError(f"{where}: duplicate id '{lid}'")
        ids.add(lid)
        _check_box(layer.get("box"), where)
        if t in ("text", "badge") and "text" not in layer:
            raise TemplateError(f"{where}: {t} layer needs 'text'")
        for ck in ("color", "fill", "text_color", "outline"):
            if ck in layer and not (isinstance(layer[ck], str) and "{" in layer[ck]):
                try:
                    parse_color(layer[ck], palette)
                except ColorError as e:
                    raise TemplateError(f"{where}.{ck}: {e}") from None
        if t == "text":
            mn, mx = layer.get("min_size", 12), layer.get("max_size", 96)
            if mn <= 0 or mx <= 0:
                raise TemplateError(f"{where}: font sizes must be positive")
            if layer.get("align", "left") not in ("left", "center", "right"):
                raise TemplateError(f"{where}: align must be left/center/right")
            if layer.get("valign", "top") not in ("top", "middle", "bottom"):
                raise TemplateError(f"{where}: valign must be top/middle/bottom")
    for size_name, ov in tpl.get("overrides", {}).items():
        for lid in ov:
            if lid not in ids:
                raise TemplateError(f"override for size '{size_name}' names unknown layer '{lid}'")
    return tpl


def layer_id(layer: dict, index: int) -> str:
    return layer.get("id", f"{layer['type']}{index}")


def resolve_for_size(tpl: dict, size_name: str) -> dict:
    """Return a deep copy with per-size overrides merged into layers."""
    out = copy.deepcopy(tpl)
    ov = tpl.get("overrides", {}).get(size_name, {})
    for i, layer in enumerate(out["layers"]):
        patch = ov.get(layer_id(layer, i))
        if patch:
            layer.update(copy.deepcopy(patch))
    out["layers"] = [l for l in out["layers"] if not l.get("hidden")]
    return out


def load_template(path) -> dict:
    p = Path(path)
    try:
        tpl = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise TemplateError(f"{p}: invalid JSON ({e})") from None
    return validate_template(tpl)
