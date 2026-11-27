def _item(client, **kw):
    payload = {"name": "Leche", "quantity": 3, "unit": "l", "min_quantity": 1, **kw}
    r = client.post("/api/items", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def _list(client):
    return client.get("/api/shopping").json()


def test_low_stock_adds_auto_entry_and_restock_removes_it(client):
    item = _item(client)
    assert _list(client) == []
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -2})  # queda 1 <= 1
    [entry] = _list(client)
    assert entry["item_id"] == item["id"] and entry["auto"] is True
    assert entry["quantity"] == 1  # 2*min - qty = 1
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": 5})
    assert _list(client) == []


def test_created_low_item_goes_to_list(client):
    _item(client, quantity=0)
    assert len(_list(client)) == 1


def test_manual_entry_free_text_and_by_name(client):
    item = _item(client, name="Huevos", quantity=12, unit="unit")
    r = client.post("/api/shopping", json={"name": "Pan"})
    assert r.status_code == 201 and r.json()["item_id"] is None
    r = client.post("/api/shopping", json={"name": "  huevos "})  # vincula por nombre
    assert r.json()["item_id"] == item["id"] and r.json()["name"] == "Huevos"
    assert r.json()["auto"] is False and r.json()["quantity"] == 1
    # No duplica: reutiliza la entrada y actualiza cantidad.
    r2 = client.post("/api/shopping", json={"name": "x", "item_id": item["id"], "quantity": 6})
    assert r2.json()["id"] == r.json()["id"] and r2.json()["quantity"] == 6
    assert len(_list(client)) == 2


def test_manual_entry_survives_restock(client):
    item = _item(client, name="Café", quantity=10, min_quantity=None, unit="unit")
    client.post("/api/shopping", json={"name": "Café"})
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": 1})
    [entry] = _list(client)
    assert entry["name"] == "Café" and entry["auto"] is False


def test_purchase_restocks_linked_item(client):
    item = _item(client, quantity=0)
    entry = _list(client)[0]  # sugerido 2*1 - 0 = 2
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={})
    assert r.status_code == 200
    assert r.json()["added"] == 2 and r.json()["item"]["quantity"] == 2
    assert _list(client) == []
    assert client.get(f"/api/items/{item['id']}").json()["quantity"] == 2


def test_purchase_custom_quantity_still_low_readds(client):
    _item(client, quantity=0, min_quantity=2)
    entry = _list(client)[0]
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={"quantity": 1})
    assert r.json()["item"]["quantity"] == 1
    [again] = _list(client)  # 1 <= 2: sigue bajo
    assert again["auto"] and again["quantity"] == 3  # nueva sugerencia: 2*2 - 1


def test_purchase_free_text_just_removes(client):
    entry = client.post("/api/shopping", json={"name": "Pan"}).json()
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={})
    assert r.json() == {"item": None, "added": 0}
    assert _list(client) == []


def test_rename_item_renames_entry(client):
    item = _item(client, quantity=0)
    client.patch(f"/api/items/{item['id']}", json={"name": "Leche entera"})
    assert _list(client)[0]["name"] == "Leche entera"


def test_delete_item_drops_auto_keeps_manual(client):
    a = _item(client, name="A", quantity=0)
    b = _item(client, name="B", quantity=5)
    client.post("/api/shopping", json={"name": "B"})
    client.delete(f"/api/items/{a['id']}")
    client.delete(f"/api/items/{b['id']}")
    [entry] = _list(client)
    assert entry["name"] == "B" and entry["item_id"] is None


def test_update_and_delete_entry(client):
    entry = client.post("/api/shopping", json={"name": "Pan"}).json()
    assert (
        client.patch(f"/api/shopping/{entry['id']}", json={"quantity": 2}).json()["quantity"] == 2
    )
    assert client.patch(f"/api/shopping/{entry['id']}", json={"quantity": 0}).status_code == 422
    assert client.delete(f"/api/shopping/{entry['id']}").status_code == 204
    assert client.delete(f"/api/shopping/{entry['id']}").status_code == 404
    assert client.post("/api/shopping", json={"name": "x", "item_id": 999}).status_code == 404
