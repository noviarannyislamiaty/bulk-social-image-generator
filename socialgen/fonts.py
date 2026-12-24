"""Font discovery: prefer DejaVu Sans via fc-list or known paths, fall back to
Pillow's bundled default font."""
from __future__ import annotations

import functools
import os
import shutil
import subprocess

from PIL import ImageFont

KNOWN_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/dejavu",
    "/usr/local/share/fonts",
    "/Library/Fonts",
    "C:\\Windows\\Fonts",
]
FILES = {False: "DejaVuSans.ttf", True: "DejaVuSans-Bold.ttf"}


@functools.lru_cache(maxsize=None)
def _fc_list() -> tuple[str, ...]:
    if not shutil.which("fc-list"):
        return ()
    try:
        out = subprocess.run(["fc-list", ":", "file"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ()
    return tuple(line.split(":")[0].strip() for line in out.splitlines() if line.strip())


@functools.lru_cache(maxsize=None)
def find_font_path(bold: bool = False) -> str | None:
    env = os.environ.get("SOCIALGEN_FONT_BOLD" if bold else "SOCIALGEN_FONT")
    if env and os.path.isfile(env):
        return env
    if os.environ.get("SOCIALGEN_NO_SYSTEM_FONTS") == "1":
        return None
    target = FILES[bold]
    for p in _fc_list():
        if os.path.basename(p) == target:
            return p
    for d in KNOWN_DIRS:
        p = os.path.join(d, target)
        if os.path.isfile(p):
            return p
    return None


@functools.lru_cache(maxsize=512)
def load_font(size: int, bold: bool = False):
    size = max(1, int(size))
    path = find_font_path(bold)
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10.1 (scalable)
    except TypeError:  # very old Pillow: fixed-size bitmap font
        return ImageFont.load_default()


def font_source(bold: bool = False) -> str:
    return find_font_path(bold) or "PIL default font"


def clear_cache() -> None:
    for f in (find_font_path, load_font, _fc_list):
        f.cache_clear()
