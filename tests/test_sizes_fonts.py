import pytest
from PIL import ImageFont

from socialgen import fonts
from socialgen.sizes import SIZES, box_inside, custom_size, get_size


def test_three_presets_dimensions():
    assert (SIZES["post"].width, SIZES["post"].height) == (1080, 1080)
    assert (SIZES["story"].width, SIZES["story"].height) == (1080, 1920)
    assert (SIZES["link"].width, SIZES["link"].height) == (1200, 628)


def test_story_safe_area_reserves_ui_zones():
    l, t, r, b = SIZES["story"].safe_box
    assert t == 250 and b == 1920 - 340 and l == 64 and r == 1016


def test_aspect():
    assert SIZES["link"].aspect == pytest.approx(1200 / 628)


def test_get_size_unknown():
    with pytest.raises(KeyError):
        get_size("billboard")


def test_custom_size():
    s = custom_size(400, 200, margin=0.1)
    assert s.safe_box == (40, 20, 360, 180)
    with pytest.raises(ValueError):
        custom_size(0, 10)


@pytest.mark.parametrize("box,inside", [((10, 10, 50, 50), True), ((0, 10, 50, 50), False), ((10, 10, 101, 50), False)])
def test_box_inside(box, inside):
    assert box_inside(box, (5, 5, 100, 100)) is inside


def test_load_font_returns_scalable_font():
    f = fonts.load_font(40)
    assert isinstance(f, ImageFont.FreeTypeFont)
    assert f.size == 40


def test_bold_font_differs_when_dejavu_present():
    if fonts.find_font_path(True) is None:
        pytest.skip("no DejaVu bold on this machine")
    assert fonts.find_font_path(True) != fonts.find_font_path(False)


def test_fallback_to_pil_default(monkeypatch):
    monkeypatch.setenv("SOCIALGEN_NO_SYSTEM_FONTS", "1")
    monkeypatch.delenv("SOCIALGEN_FONT", raising=False)
    fonts.clear_cache()
    try:
        assert fonts.find_font_path() is None
        assert fonts.font_source() == "PIL default font"
        f = fonts.load_font(30)
        assert f.getbbox("Hello")[2] > 0
    finally:
        monkeypatch.delenv("SOCIALGEN_NO_SYSTEM_FONTS")
        fonts.clear_cache()


def test_env_font_override(monkeypatch):
    path = fonts.find_font_path(True)
    if path is None:
        pytest.skip("no system font to point at")
    monkeypatch.setenv("SOCIALGEN_FONT", path)
    fonts.clear_cache()
    try:
        assert fonts.find_font_path(False) == path
    finally:
        monkeypatch.delenv("SOCIALGEN_FONT")
        fonts.clear_cache()
