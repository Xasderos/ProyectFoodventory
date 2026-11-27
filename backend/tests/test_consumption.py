"""Historial de consumo: gastar de varios lotes, guardarlo y deshacer."""


def _lot(client, qty, **kw):
    r = client.post("/api/items", json={"name": "Yogur", "quantity": qty, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_consume_logs_and_undo_restores(client):
    a, b = _lot(client, 2), _lot(client, 4)
    out = client.post(
        "/api/consumption",
        json={"lots": [{"item_id": a["id"], "quantity": 2}, {"item_id": b["id"], "quantity": 1}]},
    ).json()
    assert [i["quantity"] for i in out["items"]] == [0, 3]
    assert [(e["name"], e["quantity"], e["source"]) for e in out["entries"]] == [
        ("Yogur", 2, "voice"),
        ("Yogur", 1, "voice"),
    ]
    log = client.get("/api/consumption").json()
    assert len(log) == 2 and log[0]["id"] > log[1]["id"]  # lo último primero
    ids = [e["id"] for e in out["entries"]]
    items = client.post("/api/consumption/undo", json={"ids": ids}).json()
    assert sorted(i["quantity"] for i in items) == [2, 4]
    assert client.get("/api/consumption").json() == []


def test_consume_never_below_zero_and_triggers_shopping(client):
    a = _lot(client, 1)
    out = client.post("/api/consumption", json={"lots": [{"item_id": a["id"], "quantity": 5}]})
    assert out.json()["entries"][0]["quantity"] == 1
    [entry] = client.get("/api/shopping").json()
    assert entry["item_id"] == a["id"] and entry["auto"]


def test_consume_unknown_lot_404(client):
    r = client.post("/api/consumption", json={"lots": [{"item_id": 99, "quantity": 1}]})
    assert r.status_code == 404


def test_minus_button_logs_and_plus_same_day_cancels(client):
    a = _lot(client, 5)
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": -1})
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": -2})
    [row] = client.get("/api/consumption").json()  # una fila por lote y día
    assert (row["quantity"], row["source"]) == (3, "button")
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": 1})  # corrección
    assert client.get("/api/consumption").json()[0]["quantity"] == 2
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": 5})  # repone de más: fila fuera
    assert client.get("/api/consumption").json() == []


def test_adjust_without_track_and_clamped_at_zero(client):
    a = _lot(client, 1)
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": -1, "track": False})
    assert client.get("/api/consumption").json() == []
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": 3, "track": False})
    client.post(f"/api/items/{a['id']}/adjust", json={"delta": -10})
    assert client.get("/api/consumption").json()[0]["quantity"] == 3  # solo lo que había


def test_thrown_away_logs_waste_and_undo_removes(client):
    a = _lot(client, 2, expiry_date="2000-01-01")
    client.get("/api/items")  # lo marca caducado
    client.post(f"/api/items/{a['id']}/resolve-expired", json={"keep": False})
    [row] = client.get("/api/consumption").json()
    assert (row["quantity"], row["source"]) == (2, "waste")
    client.post(
        f"/api/items/{a['id']}/restore-expired",
        json={"expired_qty": 2, "expiry_date": "2000-01-01"},
    )
    assert client.get("/api/consumption").json() == []
