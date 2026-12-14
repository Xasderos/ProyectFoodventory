"""Histórico de lotes agotados y caducidad → agotado."""

from datetime import date, timedelta


def _item(client, **kw):
    r = client.post("/api/items", json={"name": "Yogur", "quantity": 1, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _lots(client, name="Yogur"):
    return [i for i in client.get("/api/items").json() if i["name"] == name]


def test_keeps_at_most_three_empty_lots(client):
    lots = [_item(client, added_on=f"2026-11-0{d}", full_quantity=1) for d in range(1, 6)]
    for lot in lots[:4]:
        client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1})
    remaining = _lots(client)
    empty = [i for i in remaining if i["quantity"] == 0]
    assert len(empty) == 3
    assert lots[0]["id"] not in {i["id"] for i in remaining}  # se va el más antiguo
    assert len(remaining) == 4


def test_empty_lots_pruned_keep_shopping_link(client):
    lots = [_item(client, added_on=f"2026-11-0{d}", full_quantity=1) for d in range(1, 6)]
    for lot in lots:
        client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1})
    remaining = _lots(client)
    assert len(remaining) == 3
    [entry] = client.get("/api/shopping").json()
    assert entry["item_id"] == lots[-1]["id"]


def test_expired_lot_becomes_empty_with_warning(client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    item = _item(client, quantity=2, expiry_date=yesterday)
    [lot] = _lots(client)
    assert lot["quantity"] == 0 and lot["expired_qty"] == 2
    [entry] = client.get("/api/shopping").json()  # agotado → a la compra
    assert entry["item_id"] == item["id"]

    # «Sigue bueno»: recupera la cantidad y quita la fecha.
    r = client.post(f"/api/items/{item['id']}/resolve-expired", json={"keep": True}).json()
    assert r["quantity"] == 2 and r["expiry_date"] is None and r["expired_qty"] is None
    assert client.get("/api/shopping").json() == []


def test_expired_lot_dismissed_stays_empty(client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    item = _item(client, quantity=2, expiry_date=yesterday)
    client.get("/api/items")
    r = client.post(f"/api/items/{item['id']}/resolve-expired", json={"keep": False}).json()
    assert r["quantity"] == 0 and r["expired_qty"] is None
    r = client.post(f"/api/items/{item['id']}/resolve-expired", json={})
    assert r.status_code == 409


def test_restock_clears_expired_warning(client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    item = _item(client, quantity=2, expiry_date=yesterday)
    client.get("/api/items")
    r = client.post(f"/api/items/{item['id']}/adjust", json={"delta": 1}).json()
    assert r["expired_qty"] is None


def test_today_is_not_expired(client):
    _item(client, quantity=2, expiry_date=date.today().isoformat())
    [lot] = _lots(client)
    assert lot["quantity"] == 2 and lot["expired_qty"] is None


def test_undo_resolve_expired_restores_warning(client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    item = _item(client, quantity=2, expiry_date=yesterday)
    client.get("/api/items")
    for keep in (True, False):
        client.post(f"/api/items/{item['id']}/resolve-expired", json={"keep": keep})
        r = client.post(
            f"/api/items/{item['id']}/restore-expired",
            json={"expired_qty": 2, "expiry_date": yesterday},
        ).json()
        assert r["quantity"] == 0 and r["expired_qty"] == 2 and r["expiry_date"] == yesterday
        [entry] = client.get("/api/shopping").json()
        assert entry["item_id"] == item["id"]


def test_open_and_close_lot_cleared_on_restock(client):
    lot = client.post("/api/items", json={"name": "Nata", "quantity": 1}).json()
    r = client.post(f"/api/items/{lot['id']}/open", json={"opened_on": "2026-11-20"})
    assert r.json()["items"][0]["opened_on"] == "2026-11-20"
    out = client.post(f"/api/items/{lot['id']}/open", json={"opened_on": None}).json()
    assert out["items"][0]["opened_on"] is None and out["removed"] == []
    client.post(f"/api/items/{lot['id']}/open", json={"opened_on": "2026-11-20"})
    client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1})
    [entry] = client.get("/api/shopping").json()
    out = client.post(f"/api/shopping/{entry['id']}/purchase", json={}).json()
    assert out["item"]["id"] == lot["id"] and out["item"]["opened_on"] is None


def test_open_one_unit_of_many_and_close_merges(client):
    lot = _item(client, quantity=6, expiry_date="2030-01-10")
    out = client.post(f"/api/items/{lot['id']}/open", json={"opened_on": "2026-11-20"}).json()
    piece, rest = out["items"]
    assert piece["id"] != lot["id"] and piece["quantity"] == 1 and piece["opened_on"]
    assert piece["expiry_date"] == "2030-01-10" and piece["added_on"] == lot["added_on"]
    assert rest["id"] == lot["id"] and rest["quantity"] == 5 and rest["opened_on"] is None
    # Cambiar la fecha de apertura no separa nada más
    out = client.post(f"/api/items/{piece['id']}/open", json={"opened_on": "2026-11-18"}).json()
    assert [i["id"] for i in out["items"]] == [piece["id"]]
    # Gastar medio y cerrar: vuelve a su lote
    client.post(f"/api/items/{piece['id']}/adjust", json={"delta": -0.5})
    out = client.post(f"/api/items/{piece['id']}/open", json={"opened_on": None}).json()
    assert out["removed"] == [piece["id"]] and out["items"][0]["quantity"] == 5.5
    assert [i["id"] for i in _lots(client)] == [lot["id"]]
    # el − de hoy sigue siendo corregible tras la fusión
    out = client.post(f"/api/items/{lot['id']}/add", json={"quantity": 0.5}).json()
    assert out["corrected"] == 0.5 and out["added"] == 0
    assert client.get("/api/consumption").json() == []


def test_open_single_unit_or_mass_does_not_split(client):
    for kw in ({"quantity": 1}, {"name": "Arroz", "quantity": 1000, "unit": "g"}):
        lot = _item(client, **kw)
        out = client.post(f"/api/items/{lot['id']}/open", json={"opened_on": "2026-11-20"}).json()
        assert [i["id"] for i in out["items"]] == [lot["id"]]


def test_plus_is_a_purchase_new_lot_today(client):
    old = _item(client, quantity=2, added_on="2026-11-01", expiry_date="2026-12-31")
    today = date.today().isoformat()
    out = client.post(f"/api/items/{old['id']}/add", json={"quantity": 1}).json()
    assert out["created"] and out["added"] == 1 and out["corrected"] == 0
    new = out["item"]
    assert new["id"] != old["id"] and new["added_on"] == today
    # vida útil del catálogo (remember: 2026-11-01 → 2026-12-31 = 60 d)
    assert new["expiry_date"] == (date.today() + timedelta(days=60)).isoformat()
    # segundo + el mismo día: al lote de hoy
    out = client.post(f"/api/items/{old['id']}/add", json={"quantity": 1}).json()
    assert not out["created"] and out["item"]["id"] == new["id"] and out["item"]["quantity"] == 2


def test_plus_corrects_todays_minus_first(client):
    lot = _item(client, quantity=3)
    client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1})
    out = client.post(f"/api/items/{lot['id']}/add", json={"quantity": 2}).json()
    assert out["corrected"] == 1 and out["fixed"]["id"] == lot["id"]
    assert out["added"] == 1 and out["item"]["quantity"] == 4  # comprado hoy: mismo lote
    assert client.get("/api/consumption").json() == []
    # correct=False (desde Consumo): siempre compra
    client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1})
    out = client.post(f"/api/items/{lot['id']}/add", json={"correct": False}).json()
    assert out["corrected"] == 0 and out["added"] == 3  # cantidad habitual del catálogo


def test_plus_on_empty_lot_restocks_it(client):
    lot = _item(client, quantity=1, added_on="2026-11-01")
    client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1, "track": False})
    out = client.post(f"/api/items/{lot['id']}/add", json={"quantity": 1}).json()
    assert not out["created"] and out["item"]["id"] == lot["id"]
    assert out["item"]["added_on"] == date.today().isoformat()


def test_patch_without_catalog_update(client):
    lot = _item(client, quantity=2)
    client.patch(f"/api/items/{lot['id']}", json={"quantity": 9, "update_catalog": False})
    [p] = [p for p in client.get("/api/products").json() if p["name"] == "Yogur"]
    assert p["quantity"] == 2
