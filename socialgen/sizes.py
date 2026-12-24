"""Output size presets and their platform safe areas."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SizePreset:
    name: str
    width: int
    height: int
    # safe-area insets in pixels: left, top, right, bottom
    insets: tuple[int, int, int, int]
    label: str

    @property
    def safe_box(self) -> tuple[int, int, int, int]:
        l, t, r, b = self.insets
        return (l, t, self.width - r, self.height - b)

    @property
    def aspect(self) -> float:
        return self.width / self.height


# Story keeps ~250px top / ~340px bottom clear of platform UI (profile bar,
# reply box). Feed post and link ad use a uniform ~5% margin.
SIZES: dict[str, SizePreset] = {
    "post": SizePreset("post", 1080, 1080, (54, 54, 54, 54), "Square feed post 1080x1080"),
    "story": SizePreset("story", 1080, 1920, (64, 250, 64, 340), "Vertical story 1080x1920"),
    "link": SizePreset("link", 1200, 628, (60, 32, 60, 32), "Link ad 1200x628"),
}


def get_size(name: str) -> SizePreset:
    try:
        return SIZES[name]
    except KeyError:
        raise KeyError(f"unknown size '{name}', choose from {sorted(SIZES)}") from None


def custom_size(width: int, height: int, margin: float = 0.05, name: str = "custom") -> SizePreset:
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    mx, my = int(width * margin), int(height * margin)
    return SizePreset(name, width, height, (mx, my, mx, my), f"Custom {width}x{height}")


def box_inside(box: tuple[int, int, int, int], outer: tuple[int, int, int, int]) -> bool:
    return box[0] >= outer[0] and box[1] >= outer[1] and box[2] <= outer[2] and box[3] <= outer[3]
