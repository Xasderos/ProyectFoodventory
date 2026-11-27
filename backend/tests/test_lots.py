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
    assert r.json()["opened_on"] == "2026-11-20"
    assert (
        client.post(f"/api/items/{lot['id']}/open", json={"opened_on": None}).json()["opened_on"]
        is None
    )
    client.post(f"/api/items/{lot['id']}/open", json={"opened_on": "2026-11-20"})
    client.post(f"/api/items/{lot['id']}/adjust", json={"delta": -1})
    [entry] = client.get("/api/shopping").json()
    out = client.post(f"/api/shopping/{entry['id']}/purchase", json={}).json()
    assert out["item"]["id"] == lot["id"] and out["item"]["opened_on"] is None
