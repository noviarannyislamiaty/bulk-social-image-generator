import copy
import json

import pytest

from socialgen.template import (TemplateError, load_template, missing_variables, resolve_for_size, substitute,
                                validate_template, variables_in)


def test_substitute_basic(row):
    assert substitute("Hello {name}!", row) == "Hello Sesame Bagel!"


def test_substitute_missing_kept():
    assert substitute("{a} and {b}", {"a": 1}) == "1 and {b}"


def test_substitute_format_spec_on_string_number():
    assert substitute("{price:.1f}", {"price": "3.456"}) == "3.5"


def test_substitute_bad_spec_falls_back():
    assert substitute("{x:.2f}", {"x": "n/a"}) == "n/a"


def test_substitute_escaped_braces():
    assert substitute("{{literal}} {a}", {"a": "x"}) == "{literal} x"


def test_variables_in():
    assert variables_in("{a} {b:.2f} {{c}} plain") >= {"a", "b"}


def test_missing_variables(simple_template):
    assert missing_variables(simple_template, {"name": "x"}) == {"price_label"}


def test_validate_ok(simple_template):
    assert validate_template(simple_template) is simple_template


@pytest.mark.parametrize("mutate,msg", [
    (lambda t: t.pop("layers"), "layers"),
    (lambda t: t["layers"][0].update(type="video"), "type"),
    (lambda t: t["layers"][0].update(box=[0, 0, 1]), "box"),
    (lambda t: t["layers"][0].update(box=[0, 0, 0, 0.5]), "width"),
    (lambda t: t["layers"][0].update(box=[5, 0, 0.5, 0.5]), "fractions"),
    (lambda t: t["layers"][0].pop("text"), "needs 'text'"),
    (lambda t: t["layers"][0].update(color="#zz"), "color"),
    (lambda t: t["layers"][0].update(align="justify"), "align"),
    (lambda t: t["layers"][0].update(valign="center"), "valign"),
    (lambda t: t["layers"][0].update(min_size=0), "positive"),
    (lambda t: t["layers"][1].update(id="title"), "duplicate"),
    (lambda t: t.update(background={"type": "pattern"}), "background"),
    (lambda t: t.update(background={"type": "gradient", "from": "#fff"}), "background"),
    (lambda t: t["palette"].update(bad="nope"), "palette"),
    (lambda t: t.update(overrides={"post": {"ghost": {}}}), "unknown layer"),
])
def test_validate_rejects(simple_template, mutate, msg):
    t = copy.deepcopy(simple_template)
    mutate(t)
    with pytest.raises(TemplateError, match=msg):
        validate_template(t)


def test_validate_rejects_non_dict():
    with pytest.raises(TemplateError):
        validate_template([])


def test_templated_color_skips_static_check(simple_template):
    simple_template["layers"][0]["color"] = "{accent}"
    validate_template(simple_template)


def test_resolve_for_size_merges_and_does_not_mutate(simple_template):
    simple_template["overrides"] = {"story": {"title": {"box": [0.2, 0.2, 0.6, 0.2], "max_size": 99}}}
    before = json.dumps(simple_template, sort_keys=True)
    r = resolve_for_size(simple_template, "story")
    assert r["layers"][0]["box"] == [0.2, 0.2, 0.6, 0.2] and r["layers"][0]["max_size"] == 99
    assert json.dumps(simple_template, sort_keys=True) == before
    assert resolve_for_size(simple_template, "post")["layers"][0]["box"] == [0.1, 0.1, 0.8, 0.3]


def test_resolve_hidden_layer(simple_template):
    simple_template["overrides"] = {"link": {"price": {"hidden": True}}}
    assert [l["id"] for l in resolve_for_size(simple_template, "link")["layers"]] == ["title"]


def test_load_template_file(tmp_path, simple_template):
    p = tmp_path / "t.json"
    p.write_text(json.dumps(simple_template))
    assert load_template(p)["name"] == "t"


def test_load_template_bad_json(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json")
    with pytest.raises(TemplateError, match="invalid JSON"):
        load_template(p)


@pytest.mark.parametrize("name", ["promo", "seasonal"])
def test_shipped_templates_valid(root, name):
    t = load_template(root / "templates" / f"{name}.json")
    for size in ("post", "story", "link"):
        assert resolve_for_size(t, size)["layers"]
