import json

import httpx
import pandas as pd
import pytest

from socialgen.captions import MAX_LEN, OpenAICompatibleCaptioner, get_captioner, offline_caption
from socialgen.data import enrich, load_rows


def test_enrich_discount():
    r = enrich({"price": "8.00", "old_price": "10.00"})
    assert r["discount_pct"] == 20 and r["discount_label"] == "-20%"
    assert r["price_label"] == "$8.00" and r["old_price_label"] == "$10.00"


@pytest.mark.parametrize("old", ["", "7.00", "abc", None])
def test_enrich_no_discount(old):
    r = enrich({"price": "8.00", "old_price": old})
    assert r["discount_pct"] == 0 and r["discount_label"] == ""


def test_enrich_no_price():
    assert "price_label" not in enrich({"name": "x"})


def test_load_csv_and_json_agree(tmp_path):
    rows = [{"id": "A", "name": "Bun", "price": "2.00", "old_price": "2.50"},
            {"id": "B", "name": "Loaf", "price": "5.00", "old_price": ""}]
    pd.DataFrame(rows).to_csv(tmp_path / "r.csv", index=False)
    (tmp_path / "r.json").write_text(json.dumps({"rows": rows}))
    a, b = load_rows(tmp_path / "r.csv"), load_rows(tmp_path / "r.json")
    assert [r["discount_pct"] for r in a] == [20, 0] == [r["discount_pct"] for r in b]


def test_load_csv_keeps_strings(tmp_path):
    (tmp_path / "r.csv").write_text("id,code\n1,007\n")
    assert load_rows(tmp_path / "r.csv")[0]["code"] == "007"


def test_load_json_list_and_errors(tmp_path):
    (tmp_path / "l.json").write_text(json.dumps([{"id": 1}]))
    assert load_rows(tmp_path / "l.json")[0]["id"] == 1
    (tmp_path / "bad.json").write_text(json.dumps("x"))
    with pytest.raises(ValueError):
        load_rows(tmp_path / "bad.json")
    (tmp_path / "x.xml").write_text("<a/>")
    with pytest.raises(ValueError):
        load_rows(tmp_path / "x.xml")


def test_shipped_data(root):
    rows = load_rows(root / "data" / "products.csv")
    assert len(rows) == 21
    assert all(r["id"].startswith("CK-") for r in rows)
    assert sum(1 for r in rows if r["discount_pct"]) >= 3


def test_data_script_is_reproducible(root, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_data", root / "scripts" / "make_data.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    df = m.make(tmp_path, seed=42)
    shipped = pd.read_csv(root / "data" / "products.csv", dtype=str, keep_default_na=False)
    assert df.astype(str).reset_index(drop=True).equals(shipped.astype(str))
    assert (tmp_path / "images" / "bread.png").is_file()


def test_offline_caption_deterministic_and_bounded():
    row = enrich({"id": "CK-1", "name": "Butter Croissant", "price": "3.20", "old_price": "4.00", "category": "pastry"})
    a, b = offline_caption(row), offline_caption(dict(row))
    assert a == b and len(a) <= MAX_LEN
    assert "Butter Croissant" in a and "20% off" in a and "$3.20" in a and "#Pastry" in a


def test_offline_caption_varies_by_row():
    caps = {offline_caption({"id": f"X{i}", "name": f"Bun {i}"}) for i in range(10)}
    assert len(caps) > 3


def test_offline_caption_truncates():
    assert len(offline_caption({"name": "x" * 500})) == MAX_LEN


def test_get_captioner_modes(monkeypatch):
    monkeypatch.delenv("CAPTION_API_KEY", raising=False)
    assert get_captioner("offline") is offline_caption
    assert get_captioner("llm")({"name": "Bun"}) == offline_caption({"name": "Bun"})
    with pytest.raises(ValueError):
        get_captioner("magic")


def _mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_llm_adapter_with_mock_transport():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "  Warm loaf time! #Bread "}}]})
    c = OpenAICompatibleCaptioner(api_key="k", base_url="http://llm.test/v1", model="m", client=_mock_client(handler))
    assert c.caption({"name": "Loaf"}) == "Warm loaf time! #Bread"
    assert seen["auth"] == "Bearer k" and seen["body"]["model"] == "m"
    assert "Loaf" in seen["body"]["messages"][0]["content"]


def test_llm_adapter_falls_back_on_error():
    c = OpenAICompatibleCaptioner(api_key="k", base_url="http://llm.test/v1",
                                  client=_mock_client(lambda r: httpx.Response(500)))
    assert c.caption({"name": "Loaf"}) == offline_caption({"name": "Loaf"})


def test_llm_adapter_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("CAPTION_API_KEY", raising=False)
    assert OpenAICompatibleCaptioner().available is False
