import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture
def root():
    return ROOT


@pytest.fixture
def simple_template():
    return {
        "name": "t",
        "palette": {"bg": "#FFFFFF", "ink": "#111111", "pale": "#EEEEEE", "red": "#C0392B"},
        "background": {"type": "solid", "color": "@bg"},
        "layers": [
            {"id": "title", "type": "text", "box": [0.1, 0.1, 0.8, 0.3], "text": "{name}",
             "color": "@ink", "max_size": 80, "min_size": 14},
            {"id": "price", "type": "badge", "shape": "pill", "box": [0.1, 0.6, 0.4, 0.15],
             "text": "{price_label}", "fill": "@ink", "text_color": "@bg"},
        ],
    }


@pytest.fixture
def row():
    return {"id": "R1", "name": "Sesame Bagel", "price": "3.50", "price_label": "$3.50", "discount_pct": 0}


@pytest.fixture
def asset_dir(tmp_path):
    d = tmp_path / "assets"
    d.mkdir()
    Image.new("RGB", (100, 60), (200, 50, 50)).save(d / "photo.png")
    return d
