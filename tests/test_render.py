import numpy as np
import pytest
from PIL import Image

from socialgen.render import Renderer, gradient, is_truthy, measured_contrast, px_box, render
from socialgen.sizes import SIZES, custom_size

SMALL = custom_size(400, 400, 0.05, name="small")


def codes(res):
    return [i.code for i in res.issues]


@pytest.mark.parametrize("size", ["post", "story", "link"])
def test_render_each_preset_dimensions(simple_template, row, size):
    res = render(simple_template, row, size)
    assert res.image.size == (SIZES[size].width, SIZES[size].height)
    assert res.image.mode == "RGB"
    assert res.ok


def test_clean_render_has_no_issues(simple_template, row):
    assert render(simple_template, row, SMALL).issues == []


def test_text_actually_drawn(simple_template, row):
    res = render(simple_template, row, SMALL)
    arr = np.asarray(res.image)
    title = arr[40:160, 40:360]
    assert (title < 100).any()  # dark ink pixels present


def test_px_box():
    assert px_box([0.1, 0.2, 0.5, 0.25], SIZES["post"]) == (108, 216, 648, 486)


def test_gradient_endpoints():
    g = np.asarray(gradient((50, 100), (0, 0, 0), (255, 255, 255), 90))
    assert g[0, 0].tolist() == [0, 0, 0] and g[-1, 0].tolist() == [255, 255, 255]
    h = np.asarray(gradient((100, 50), (0, 0, 0), (200, 0, 0), 0))
    assert h[0, 0, 0] == 0 and h[0, -1, 0] == 200


def test_gradient_background_template(simple_template, row):
    simple_template["background"] = {"type": "gradient", "from": "#FFFFFF", "to": "#DDDDDD", "angle": 90}
    img = np.asarray(render(simple_template, row, SMALL).image)
    assert img[0, 0].sum() > img[-1, 0].sum()


@pytest.mark.parametrize("v,expected", [(None, False), ("", False), ("0", False), ("false", False),
                                        (float("nan"), False), (0, False), (12, True), ("yes", True)])
def test_is_truthy(v, expected):
    assert is_truthy(v) is expected


def test_measured_contrast_uniform():
    img = Image.new("RGB", (50, 50), (255, 255, 255))
    ratio, med = measured_contrast(img, (0, 0, 50, 50), (0, 0, 0))
    assert ratio == pytest.approx(21.0) and med == (255, 255, 255)


def test_low_contrast_detected(simple_template, row):
    simple_template["layers"][0]["color"] = "@pale"
    res = render(simple_template, row, SMALL)
    assert "LOW_CONTRAST" in codes(res) and not res.ok
    meta = next(l for l in res.layers if l["id"] == "title")
    assert meta["contrast"] < meta["required"]


def test_low_contrast_warning_when_not_strict(simple_template, row):
    simple_template["layers"][0].update(color="@pale", contrast_strict=False)
    res = render(simple_template, row, SMALL)
    assert res.ok and "LOW_CONTRAST" in codes(res)


def test_auto_contrast_fixes(simple_template, row):
    simple_template["layers"][0].update(color="@pale", auto_contrast=True)
    res = render(simple_template, row, SMALL)
    assert "CONTRAST_AUTOFIXED" in codes(res) and "LOW_CONTRAST" not in codes(res)
    assert next(l for l in res.layers if l["id"] == "title")["color"] in ("#111111", "#000000")


def test_contrast_measured_against_real_pixels(simple_template, row):
    # white text over a dark rectangle passes even though page bg is white
    simple_template["layers"].insert(0, {"id": "panel", "type": "rect", "box": [0, 0, 1, 0.5], "fill": "#202020"})
    simple_template["layers"][1]["color"] = "#FFFFFF"
    assert "LOW_CONTRAST" not in codes(render(simple_template, row, SMALL))


def test_contrast_level_aaa_is_stricter(simple_template, row):
    simple_template["layers"][0].update(color="#767676", min_size=10, max_size=12)
    assert "LOW_CONTRAST" not in codes(render(simple_template, row, SMALL))
    simple_template["layers"][0]["contrast_level"] = "AAA"
    assert "LOW_CONTRAST" in codes(render(simple_template, row, SMALL))


def test_overflow_reported(simple_template, row):
    row["name"] = "very long product name " * 40
    simple_template["layers"][0].update(min_size=40)
    res = render(simple_template, row, SMALL)
    assert "TEXT_OVERFLOW" in codes(res)
    assert next(l for l in res.layers if l["id"] == "title")["overflow"] is True


def test_font_scales_with_canvas(simple_template, row):
    big = render(simple_template, row, "post")
    link = render(simple_template, row, "link")
    fb = next(l for l in big.layers if l["id"] == "title")["font_px"]
    fl = next(l for l in link.layers if l["id"] == "title")["font_px"]
    assert fl < fb


def test_safe_area_violation(simple_template, row):
    simple_template["layers"][0]["box"] = [0.0, 0.0, 0.5, 0.1]
    res = render(simple_template, row, "story")
    assert "OUTSIDE_SAFE_AREA" in codes(res)


def test_shape_not_checked_for_safe_area(simple_template, row):
    simple_template["layers"].insert(0, {"id": "bleed", "type": "rect", "box": [0, 0, 1, 1], "fill": "#FFFFFF"})
    assert "OUTSIDE_SAFE_AREA" not in codes(render(simple_template, row, SMALL))


def test_missing_variable_warning(simple_template):
    res = render(simple_template, {"id": "x", "name": "Only name"}, SMALL)
    assert "MISSING_VARIABLE" in codes(res)


def test_show_if_skips_layer(simple_template, row):
    simple_template["layers"].append({"id": "disc", "type": "badge", "box": [0.6, 0.6, 0.3, 0.3],
                                      "text": "-{discount_pct}%", "show_if": "discount_pct"})
    res = render(simple_template, row, SMALL)
    assert next(l for l in res.layers if l["id"] == "disc")["skipped"] is True
    row["discount_pct"] = 20
    res2 = render(simple_template, row, SMALL)
    assert next(l for l in res2.layers if l["id"] == "disc")["skipped"] is False
    assert not np.array_equal(np.asarray(res.image), np.asarray(res2.image))


def test_badge_circle_fill(simple_template, row):
    simple_template["layers"] = [{"id": "b", "type": "badge", "shape": "circle", "box": [0.25, 0.25, 0.5, 0.5],
                                  "text": "", "fill": "#C0392B"}]
    img = render(simple_template, row, SMALL).image
    assert img.getpixel((200, 120)) == (192, 57, 43)  # inside circle, away from text
    assert img.getpixel((105, 105)) == (255, 255, 255)  # corner of box, outside circle


def test_image_layer_loaded(simple_template, row, asset_dir):
    simple_template["layers"] = [{"id": "p", "type": "image", "box": [0, 0, 0.5, 0.5], "src": "{img}"}]
    row["img"] = "photo.png"
    res = Renderer(simple_template, asset_dir).render(row, SMALL)
    assert res.issues == [] and res.image.getpixel((100, 100)) == (200, 50, 50)


def test_image_contain_letterbox(simple_template, row, asset_dir):
    simple_template["layers"] = [{"id": "p", "type": "image", "box": [0, 0, 0.5, 0.5], "src": "photo.png",
                                  "fit": "contain"}]
    img = Renderer(simple_template, asset_dir).render(row, SMALL).image
    assert img.getpixel((100, 5)) == (255, 255, 255)  # top band stays background
    assert img.getpixel((100, 100)) == (200, 50, 50)


def test_image_rounded_corners(simple_template, row, asset_dir):
    simple_template["layers"] = [{"id": "p", "type": "image", "box": [0, 0, 0.5, 0.5], "src": "photo.png",
                                  "radius": 0.5}]
    img = Renderer(simple_template, asset_dir).render(row, SMALL).image
    assert img.getpixel((2, 2)) == (255, 255, 255)
    assert img.getpixel((100, 100)) == (200, 50, 50)


def test_missing_image_placeholder(simple_template, row, tmp_path):
    simple_template["layers"] = [{"id": "p", "type": "image", "box": [0, 0, 0.5, 0.5], "src": "nope.png"}]
    res = Renderer(simple_template, tmp_path).render(row, SMALL)
    assert codes(res) == ["MISSING_IMAGE"]
    assert res.image.getpixel((100, 30)) != (255, 255, 255)


def test_optional_empty_image_silent(simple_template, row, tmp_path):
    simple_template["layers"] = [{"id": "p", "type": "image", "box": [0, 0, 0.5, 0.5], "src": "{img}",
                                  "required": False}]
    row["img"] = ""
    assert Renderer(simple_template, tmp_path).render(row, SMALL).issues == []


def test_rect_opacity_blends(simple_template, row):
    simple_template["layers"] = [{"id": "r", "type": "rect", "box": [0, 0, 1, 1], "fill": "#000000", "opacity": 0.5}]
    px = render(simple_template, row, SMALL).image.getpixel((200, 200))
    assert 120 <= px[0] <= 135


def test_ellipse_and_outline(simple_template, row):
    simple_template["layers"] = [{"id": "e", "type": "ellipse", "box": [0.25, 0.25, 0.5, 0.5], "fill": "#00FF00",
                                  "outline": "#0000FF", "outline_width": 6}]
    img = render(simple_template, row, SMALL).image
    assert img.getpixel((200, 200)) == (0, 255, 0)
    assert img.getpixel((200, 102)) == (0, 0, 255)


def test_text_alignment_right(simple_template, row):
    simple_template["layers"] = [{"id": "t", "type": "text", "box": [0, 0, 1, 0.2], "text": "Hi", "color": "#000",
                                  "max_size": 40, "min_size": 40, "align": "right"}]
    arr = np.asarray(render(simple_template, row, SMALL).image)
    cols = np.where((arr[:80] < 100).all(axis=2).any(axis=0))[0]
    assert cols.min() > 300


def test_uppercase(simple_template, row):
    simple_template["layers"][0]["uppercase"] = True
    a = np.asarray(render(simple_template, row, SMALL).image)
    simple_template["layers"][0]["uppercase"] = False
    b = np.asarray(render(simple_template, row, SMALL).image)
    assert not np.array_equal(a, b)


def test_row_driven_color(simple_template, row):
    simple_template["layers"][0]["color"] = "{accent}"
    row["accent"] = "#EEEEEE"
    assert "LOW_CONTRAST" in codes(render(simple_template, row, SMALL))
    row["accent"] = "#000000"
    assert "LOW_CONTRAST" not in codes(render(simple_template, row, SMALL))


def test_deterministic_output(simple_template, row):
    a = np.asarray(render(simple_template, row, SMALL).image)
    b = np.asarray(render(simple_template, row, SMALL).image)
    assert np.array_equal(a, b)


def test_issue_carries_context(simple_template, row):
    simple_template["layers"][0]["color"] = "@pale"
    i = next(i for i in render(simple_template, row, "post").issues if i.code == "LOW_CONTRAST")
    d = i.to_dict()
    assert d["size"] == "post" and d["row_id"] == "R1" and d["layer"] == "title" and d["level"] == "error"
