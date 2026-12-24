import pytest

from socialgen.colors import (ColorError, best_text_color, contrast_ratio, lerp_color, palette_contrast_matrix,
                              parse_color, passes, relative_luminance, required_ratio, to_hex)


@pytest.mark.parametrize("value,expected", [
    ("#FFFFFF", (255, 255, 255)), ("#000", (0, 0, 0)), ("abc", (170, 187, 204)),
    ("#11223344", (17, 34, 51)), ("white", (255, 255, 255)), ([1, 2, 3], (1, 2, 3)), ((9, 8, 7, 255), (9, 8, 7)),
])
def test_parse_color_formats(value, expected):
    assert parse_color(value) == expected


def test_parse_palette_reference():
    assert parse_color("@brand", {"brand": "#102030"}) == (16, 32, 48)


@pytest.mark.parametrize("bad", ["#12", "zzzzzz", "@nope", 12, [1, 2], [0, 0, 300]])
def test_parse_color_rejects(bad):
    with pytest.raises(ColorError):
        parse_color(bad, {"x": "#000"})


def test_luminance_extremes():
    assert relative_luminance((0, 0, 0)) == 0
    assert relative_luminance((255, 255, 255)) == pytest.approx(1.0)


def test_contrast_black_white_is_21():
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)


def test_contrast_symmetric_and_identity():
    a, b = (12, 120, 200), (240, 230, 10)
    assert contrast_ratio(a, b) == pytest.approx(contrast_ratio(b, a))
    assert contrast_ratio(a, a) == pytest.approx(1.0)


def test_known_wcag_value_777():
    # #777777 on white is the classic ~4.48:1 just-below-AA example
    assert contrast_ratio(parse_color("#777777"), (255, 255, 255)) == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("px,bold,level,expected", [
    (16, False, "AA", 4.5), (24, False, "AA", 3.0), (19, True, "AA", 3.0), (18, True, "AA", 4.5),
    (16, False, "AAA", 7.0), (30, False, "AAA", 4.5),
])
def test_required_ratio(px, bold, level, expected):
    assert required_ratio(px, bold, level) == expected


def test_passes_uses_size():
    grey = parse_color("#949494")  # ~3.03:1 on white
    assert passes(grey, (255, 255, 255), font_px=40)
    assert not passes(grey, (255, 255, 255), font_px=16)


def test_best_text_color_default():
    assert best_text_color((20, 20, 20)) == (255, 255, 255)
    assert best_text_color((250, 250, 200)) == (0, 0, 0)


def test_best_text_color_candidates_and_empty():
    assert best_text_color((255, 255, 255), [(200, 200, 200), (10, 10, 90)]) == (10, 10, 90)
    with pytest.raises(ValueError):
        best_text_color((0, 0, 0), [])


def test_to_hex_and_lerp():
    assert to_hex((255, 0, 16)) == "#FF0010"
    assert lerp_color((0, 0, 0), (100, 200, 50), 0.5) == (50, 100, 25)
    assert lerp_color((0, 0, 0), (10, 10, 10), 5) == (10, 10, 10)


def test_palette_matrix_pairs():
    m = palette_contrast_matrix({"a": "#000000", "b": "#FFFFFF", "c": "#777777"})
    assert len(m) == 3
    ab = next(p for p in m if p["a"] == "a" and p["b"] == "b")
    assert ab["ratio"] == 21.0 and ab["aaa_normal"]
    bc = next(p for p in m if {p["a"], p["b"]} == {"b", "c"})
    assert not bc["aa_normal"] and bc["aa_large"]
