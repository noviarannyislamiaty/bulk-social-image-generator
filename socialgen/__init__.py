"""socialgen: template-driven bulk social image generator built on Pillow."""

__version__ = "1.0.0"

from .colors import contrast_ratio, parse_color, relative_luminance  # noqa: F401
from .sizes import SIZES, get_size  # noqa: F401
