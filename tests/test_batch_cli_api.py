import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from socialgen import api as api_mod
from socialgen.batch import run_batch, slugify
from socialgen.cli import main
from socialgen.contact import contact_sheet
from socialgen.data import load_rows
from socialgen.template import load_template


@pytest.fixture(scope="module")
def promo_run(tmp_path_factory):
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    out = tmp_path_factory.mktemp("promo")
    rows = load_rows(root / "data" / "products.csv")
    rep = run_batch(load_template(root / "templates" / "promo.json"), rows, out, base_dir=root / "data")
    return out, rep


def test_slugify():
    assert slugify("CK-001 / Big Loaf!") == "ck-001-big-loaf"
    assert slugify("!!!") == "row"


def test_batch_counts(promo_run):
    out, rep = promo_run
    s = rep["summary"]
    assert s["rows"] == 21 and s["images"] == 63
    assert len(list((out / "images").glob("*.png"))) == 63


def test_batch_detects_seeded_edge_cases(promo_run):
    _, rep = promo_run
    ov = [i for i in rep["issues"] if i["code"] == "TEXT_OVERFLOW"]
    miss = [i for i in rep["issues"] if i["code"] == "MISSING_IMAGE"]
    assert {i["row_id"] for i in ov} == {"CK-004"}
    assert {i["row_id"] for i in miss} == {"CK-008"} and len(miss) == 3


def test_promo_template_has_no_contrast_or_safe_area_issues(promo_run):
    _, rep = promo_run
    assert "LOW_CONTRAST" not in rep["summary"]["issues_by_code"]
    assert "OUTSIDE_SAFE_AREA" not in rep["summary"]["issues_by_code"]


def test_batch_artifacts(promo_run):
    out, rep = promo_run
    for f in ("report.json", "issues.csv", "captions.csv", "contact_sheet.png"):
        assert (out / f).is_file()
    assert json.loads((out / "report.json").read_text())["summary"]["images"] == 63
    assert len((out / "captions.csv").read_text().strip().splitlines()) == 22
    assert Image.open(out / "contact_sheet.png").width > 1000


def test_batch_output_sizes(promo_run):
    out, _ = promo_run
    assert Image.open(out / "images" / "ck-001_story.png").size == (1080, 1920)
    assert Image.open(out / "images" / "ck-001_link.png").size == (1200, 628)


def test_seasonal_flags_weak_accent(root, tmp_path):
    rows = [r for r in load_rows(root / "data" / "products.csv")]
    weak = [r for r in rows if r["accent"] == "#E8C468"][:1]
    strong = [r for r in rows if r["accent"] == "#2F4B3A"][:1]
    tpl = load_template(root / "templates" / "seasonal.json")
    rep = run_batch(tpl, weak + strong, tmp_path, sizes=("post",), base_dir=root / "data", caption_mode=None)
    lc = {i["row_id"] for i in rep["issues"] if i["code"] == "LOW_CONTRAST"}
    assert lc == {weak[0]["id"]}


def test_batch_limit_and_unknown_size(simple_template, row, tmp_path):
    rep = run_batch(simple_template, [row, dict(row, id="R2")], tmp_path, sizes=("post",), limit=1, sheet=False)
    assert rep["summary"]["images"] == 1 and not (tmp_path / "contact_sheet.png").exists()
    with pytest.raises(KeyError):
        run_batch(simple_template, [row], tmp_path / "x", sizes=("tv",))


def test_contact_sheet_grid_and_flags():
    items = [(f"i{i}", Image.new("RGB", (100, 200), (0, 0, 255))) for i in range(5)]
    s = contact_sheet(items, thumb=50, cols=2, pad=10, label_h=20, flagged={"i0"})
    assert s.size == (2 * 60 + 10, 3 * 80 + 10)
    assert s.getpixel((10 + 12 - 2, 10)) == (215, 38, 61)  # red frame on flagged thumb
    assert contact_sheet([]).size[0] > 0


def test_cli_render(root, tmp_path, capsys):
    code = main(["render", "--template", str(root / "templates/promo.json"), "--data",
                 str(root / "data/products.csv"), "--out", str(tmp_path), "--limit", "2", "--sizes", "post,link"])
    assert code == 0
    assert "rendered 4 images" in capsys.readouterr().out


def test_cli_fail_on_error(root, tmp_path):
    code = main(["render", "--template", str(root / "templates/promo.json"), "--data",
                 str(root / "data/products.csv"), "--out", str(tmp_path), "--limit", "4", "--sizes", "post",
                 "--captions", "none", "--no-sheet", "--fail-on-error"])
    assert code == 2  # CK-004 overflows
    assert not (tmp_path / "captions.csv").exists()


def test_cli_validate(root, capsys):
    code = main(["validate", "--template", str(root / "templates/promo.json"), "--data",
                 str(root / "data/products.csv"), "--limit", "3", "--sizes", "post"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["images"] == 3


def test_cli_palette_and_fonts(root, capsys):
    assert main(["palette", "--template", str(root / "templates/promo.json")]) == 0
    out = capsys.readouterr().out
    assert "cream" in out and "FAIL" in out and "AA" in out
    assert main(["fonts"]) == 0
    assert "regular" in capsys.readouterr().out


def test_cli_bad_template(tmp_path, capsys):
    p = tmp_path / "t.json"
    p.write_text('{"layers": [{"type": "nope", "box": [0,0,1,1]}]}')
    assert main(["palette", "--template", str(p)]) == 1
    assert "error" in capsys.readouterr().err


@pytest.fixture
def client():
    return TestClient(api_mod.app)


def test_api_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and {"promo", "seasonal"} <= set(r.json()["templates"])
    assert client.get("/templates").json()["templates"] == r.json()["templates"]


def test_api_render_png(client):
    r = client.post("/render", json={"template": "promo", "size": "link",
                                     "row": {"id": "X", "name": "Rye", "price": "4", "old_price": "5",
                                             "tagline": "Dark and tangy", "image": "images/bread.png"}})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    from io import BytesIO
    assert Image.open(BytesIO(r.content)).size == (1200, 628)
    assert r.headers["x-issue-count"] == "0"


def test_api_report_mode(client):
    r = client.post("/render?report=true", json={"template": "promo", "row": {"name": "Bun"}})
    body = r.json()
    assert r.status_code == 200 and body["size"] == "post"
    assert "MISSING_VARIABLE" in {i["code"] for i in body["issues"]} and body["caption"]


def test_api_inline_template(client, simple_template):
    r = client.post("/render", json={"template_spec": simple_template, "row": {"name": "A", "price": "1"},
                                     "size": "story"})
    assert r.status_code == 200


def test_api_errors(client, simple_template):
    assert client.post("/render", json={"template": "nope"}).status_code == 404
    assert client.post("/render", json={"template": "promo", "size": "tv"}).status_code == 422
    simple_template["layers"][0]["type"] = "video"
    assert client.post("/render", json={"template_spec": simple_template}).status_code == 422
