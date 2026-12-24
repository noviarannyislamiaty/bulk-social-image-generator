from socialgen.fonts import load_font
from socialgen.textfit import fit_text, line_height, text_width, wrap_text


def test_wrap_respects_width():
    f = load_font(20)
    lines = wrap_text("the quick brown fox jumps over the lazy dog " * 3, f, 150)
    assert len(lines) > 1
    assert all(text_width(l, f) <= 150 for l in lines)


def test_wrap_keeps_all_words():
    f = load_font(18)
    text = "alpha beta gamma delta epsilon zeta"
    assert " ".join(wrap_text(text, f, 90)).split() == text.split()


def test_wrap_explicit_newlines():
    f = load_font(18)
    assert wrap_text("one\ntwo", f, 1000) == ["one", "two"]
    assert wrap_text("a\n\nb", f, 1000) == ["a", "", "b"]


def test_wrap_hard_breaks_long_word():
    f = load_font(20)
    lines = wrap_text("Supercalifragilisticexpialidocious", f, 60)
    assert len(lines) > 2
    assert "".join(lines) == "Supercalifragilisticexpialidocious"


def test_line_height_positive_and_scales():
    assert line_height(load_font(40)) > line_height(load_font(20)) > 0


def test_fit_short_text_uses_max_size():
    r = fit_text("Hi", 500, 300, max_size=60, min_size=10)
    assert r.size == 60 and not r.overflow


def test_fit_shrinks_for_long_text():
    r = fit_text("A fairly long product name that must wrap onto several lines", 300, 120, 80, 10)
    assert 10 <= r.size < 80
    assert r.height <= 120 and r.width <= 300 and not r.overflow


def test_fit_is_maximal():
    text = "Brown butter cookie with sea salt"
    r = fit_text(text, 320, 140, 120, 8)
    bigger = fit_text(text, 320, 140, r.size + 1, r.size + 1)
    assert bigger.overflow


def test_fit_overflow_truncates_with_ellipsis():
    r = fit_text("word " * 200, 200, 60, 40, 20)
    assert r.overflow and r.truncated
    assert r.lines[-1].endswith("…")
    assert r.height <= 60 or len(r.lines) == 1


def test_fit_max_lines():
    r = fit_text("one two three four five six seven", 2000, 2000, 30, 30, max_lines=1)
    assert len(r.lines) == 1


def test_fit_prefers_not_breaking_words():
    r = fit_text("-28%", 120, 120, 64, 10, bold=True)
    assert r.lines == ["-28%"]


def test_fit_swapped_bounds():
    r = fit_text("Hi", 500, 500, 10, 40)
    assert r.size == 40
