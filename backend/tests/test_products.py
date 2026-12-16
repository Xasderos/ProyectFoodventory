from datetime import date, timedelta


def _item(client, **kw):
    payload = {"name": "Leche", "quantity": 2, "unit": "l", "location": "fridge", **kw}
    r = client.post("/api/items", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def _products(client):
    return client.get("/api/products").json()


def test_create_item_remembers_product(client):
    exp = (date.today() + timedelta(days=10)).isoformat()
    _item(client, category="Lácteos", low_alert=25, expiry_date=exp)
    [p] = _products(client)
    assert p["name"] == "Leche" and p["quantity"] == 2 and p["unit"] == "l"
    assert p["category"] == "Lácteos" and p["low_alert"] == 25 and p["expiry_days"] == 10


def test_lot_without_date_keeps_shelf_life(client):
    exp = (date.today() + timedelta(days=10)).isoformat()
    item = _item(client, expiry_date=exp)
    client.patch(f"/api/items/{item['id']}", json={"expiry_date": None})
    _item(client)  # otro lote sin fecha
    [p] = _products(client)
    assert p["expiry_days"] == 10
    client.patch(f"/api/products/{p['id']}", json={"expiry_days": None})  # solo así se olvida
    assert _products(client)[0]["expiry_days"] is None


def test_product_survives_item_delete_and_keeps_latest(client):
    item = _item(client)
    client.patch(f"/api/items/{item['id']}", json={"unit": "ml", "quantity": 500})
    client.delete(f"/api/items/{item['id']}")
    [p] = _products(client)
    assert p["unit"] == "ml" and p["quantity"] == 500


def test_same_name_case_insensitive_is_one_product(client):
    _item(client, name="Leche")
    _item(client, name="LECHE", location="cupboard")
    [p] = _products(client)
    assert p["name"] == "LECHE" and p["location"] == "cupboard"


def test_adjust_does_not_change_product(client):
    item = _item(client, quantity=6, unit="unit")
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -5})
    assert _products(client)[0]["quantity"] == 6


def test_undo_delete_does_not_touch_product(client):
    item = _item(client, quantity=6, unit="unit")
    client.patch(f"/api/items/{item['id']}", json={"quantity": 4})
    _item(client, quantity=1, unit="unit", full_quantity=4)  # "Deshacer" de un borrado
    assert _products(client)[0]["quantity"] == 4


def test_product_crud(client):
    r = client.post("/api/products", json={"name": "Arroz", "unit": "kg", "expiry_days": 365})
    assert r.status_code == 201 and r.json()["low_alert"] == 0
    pid = r.json()["id"]
    assert client.post("/api/products", json={"name": "arroz"}).status_code == 409
    r = client.patch(f"/api/products/{pid}", json={"name": "Arroz basmati", "expiry_days": None})
    assert r.json()["name"] == "Arroz basmati" and r.json()["expiry_days"] is None
    assert client.patch(f"/api/products/{pid}", json={"unit": None}).status_code == 422
    assert client.delete(f"/api/products/{pid}").status_code == 204
    assert _products(client) == []


def test_rename_conflict(client):
    client.post("/api/products", json={"name": "A"})
    b = client.post("/api/products", json={"name": "B"}).json()
    assert client.patch(f"/api/products/{b['id']}", json={"name": "a"}).status_code == 409


def test_open_days_manual_and_kept_by_remember(client):
    _item(client)
    [p] = _products(client)
    assert p["open_days"] is None  # por defecto: reglas del frontend
    r = client.patch(f"/api/products/{p['id']}", json={"open_days": 3})
    assert r.status_code == 200 and r.json()["open_days"] == 3
    _item(client, quantity=1)  # el alta de otro lote no lo pisa
    assert _products(client)[0]["open_days"] == 3
    assert client.patch(f"/api/products/{p['id']}", json={"open_days": 0}).status_code == 422
    client.patch(f"/api/products/{p['id']}", json={"open_days": None})
    assert _products(client)[0]["open_days"] is None
