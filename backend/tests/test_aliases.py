"""Alias de productos y compra de productos del catálogo sin lotes en casa."""

from datetime import date, timedelta


def _product(client, **kw):
    payload = {"name": "Leche", "quantity": 6, "unit": "l", "location": "cupboard", **kw}
    r = client.post("/api/products", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def test_aliases_cleaned_and_unique(client):
    p = _product(client, aliases=[" LECHE SEMI HAC ", "leche semi hac", "leche", ""])
    assert p["aliases"] == ["LECHE SEMI HAC"]
    r = client.post("/api/products", json={"name": "Leche semi hac"})
    assert r.status_code == 409
    other = _product(client, name="Pan", unit="unit", aliases=[])
    r = client.patch(f"/api/products/{other['id']}", json={"aliases": ["leche"]})
    assert r.status_code == 409
    r = client.patch(f"/api/products/{p['id']}", json={"name": "Leche semi hac"})
    assert r.json()["aliases"] == []  # pasa a ser el nombre


def test_item_with_alias_joins_product(client):
    _product(client, aliases=["LECHE SEMI HAC"])
    a = client.post("/api/items", json={"name": "Leche", "quantity": 1, "unit": "l"}).json()
    b = client.post("/api/items", json={"name": "leche semi hac", "quantity": 1, "unit": "l"})
    assert b.json()["name"] == "Leche"
    [p] = client.get("/api/products").json()
    assert p["name"] == "Leche" and p["aliases"] == ["LECHE SEMI HAC"]
    r = client.post("/api/shopping", json={"name": "LECHE SEMI HAC"}).json()
    assert r["name"] == "Leche" and r["item_id"] in (a["id"], b.json()["id"])


def test_catalog_product_without_lots_gets_quantity_and_lot_on_purchase(client):
    _product(client, expiry_days=10, aliases=["LECHE SEMI"])
    entry = client.post("/api/shopping", json={"name": "leche semi"}).json()
    assert entry["name"] == "Leche" and entry["item_id"] is None and entry["quantity"] == 6
    out = client.post(f"/api/shopping/{entry['id']}/purchase", json={}).json()
    assert out["created"] and out["added"] == 6
    item = out["item"]
    assert item["name"] == "Leche" and item["quantity"] == 6 and item["unit"] == "l"
    assert item["location"] == "cupboard"
    assert item["expiry_date"] == (date.today() + timedelta(days=10)).isoformat()


def test_said_quantity_kept_and_no_duplicate_free_entry(client):
    _product(client)
    e1 = client.post("/api/shopping", json={"name": "Leche", "quantity": 2}).json()
    e2 = client.post("/api/shopping", json={"name": "leche", "quantity": 3}).json()
    assert e1["id"] == e2["id"] and e2["quantity"] == 3
    out = client.post(f"/api/shopping/{e1['id']}/purchase", json={}).json()
    assert out["item"]["quantity"] == 3
