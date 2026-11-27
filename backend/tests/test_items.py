def _create(client, **kw):
    payload = {"name": "Leche", "quantity": 2, "unit": "l", "location": "fridge", **kw}
    r = client.post("/api/items", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_create_and_list(client):
    item = _create(client)
    assert item["id"] and item["name"] == "Leche" and item["unit"] == "l"
    assert [i["id"] for i in client.get("/api/items").json()] == [item["id"]]


def test_create_normalizes_strings(client):
    item = _create(client, name="  Arroz  ", category="", notes="   ")
    assert item["name"] == "Arroz" and item["category"] is None and item["notes"] is None


def test_create_validation(client):
    assert client.post("/api/items", json={"name": ""}).status_code == 422
    assert client.post("/api/items", json={"name": "X", "quantity": -1}).status_code == 422
    assert client.post("/api/items", json={"name": "X", "location": "garage"}).status_code == 422


def test_filter_and_search(client):
    _create(client, name="Leche", location="fridge")
    _create(client, name="Guisantes", location="freezer", category="Verdura")
    _create(client, name="Lentejas", location="cupboard", category="Legumbres")
    assert [i["name"] for i in client.get("/api/items?location=freezer").json()] == ["Guisantes"]
    assert [i["name"] for i in client.get("/api/items?q=LEG").json()] == ["Lentejas"]
    assert [i["name"] for i in client.get("/api/items?q=verd").json()] == ["Guisantes"]


def test_order_by_expiry_then_name(client):
    _create(client, name="B sin fecha")
    _create(client, name="A sin fecha")
    _create(client, name="Tarde", expiry_date="2030-01-01")
    _create(client, name="Pronto", expiry_date="2026-01-01")
    names = [i["name"] for i in client.get("/api/items").json()]
    assert names == ["Pronto", "Tarde", "A sin fecha", "B sin fecha"]


def test_patch_partial(client):
    item = _create(client)
    r = client.patch(f"/api/items/{item['id']}", json={"quantity": 5})
    assert r.status_code == 200 and r.json()["quantity"] == 5 and r.json()["name"] == "Leche"
    # Se puede borrar un opcional enviando null...
    r = client.patch(f"/api/items/{item['id']}", json={"expiry_date": None})
    assert r.status_code == 200
    # ...pero no un obligatorio.
    assert client.patch(f"/api/items/{item['id']}", json={"name": None}).status_code == 422


def test_adjust_never_negative(client):
    item = _create(client, quantity=1)
    assert client.post(f"/api/items/{item['id']}/adjust", json={"delta": 2}).json()["quantity"] == 3
    assert (
        client.post(f"/api/items/{item['id']}/adjust", json={"delta": -10}).json()["quantity"] == 0
    )


def test_delete_and_404(client):
    item = _create(client)
    assert client.delete(f"/api/items/{item['id']}").status_code == 204
    assert client.get(f"/api/items/{item['id']}").status_code == 404
    assert client.delete(f"/api/items/{item['id']}").status_code == 404
