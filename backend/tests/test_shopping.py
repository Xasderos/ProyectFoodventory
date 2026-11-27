def _item(client, **kw):
    payload = {"name": "Leche", "quantity": 3, "unit": "l", "low_alert": 50, **kw}
    r = client.post("/api/items", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def _list(client):
    return client.get("/api/shopping").json()


def test_low_stock_adds_auto_entry_and_restock_removes_it(client):
    item = _item(client, quantity=4)  # 50 % de 4 = 2
    assert item["full_quantity"] == 4 and _list(client) == []
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -1})  # 3 > 2
    assert _list(client) == []
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -1})  # 2 <= 2
    [entry] = _list(client)
    assert entry["item_id"] == item["id"] and entry["auto"] is True
    assert entry["quantity"] == 2  # hasta el stock completo: 4 - 2
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": 5})
    assert _list(client) == []


def test_default_alert_is_when_empty(client):
    r = client.post("/api/items", json={"name": "Sal", "quantity": 2})
    item = r.json()
    assert item["low_alert"] == 0
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -1})
    assert _list(client) == []
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -1})  # agotado
    [entry] = _list(client)
    assert entry["quantity"] == 2


def test_no_alert_and_invalid_alert(client):
    _item(client, quantity=0, low_alert=None)
    assert _list(client) == []
    r = client.post("/api/items", json={"name": "X", "low_alert": 30})
    assert r.status_code == 422


def test_full_quantity_grows_and_resets_on_edit(client):
    item = _item(client, quantity=4, low_alert=25)
    r = client.post(f"/api/items/{item['id']}/adjust", json={"delta": 4})
    assert r.json()["full_quantity"] == 8  # sube sola
    r = client.patch(f"/api/items/{item['id']}", json={"quantity": 6})
    assert r.json()["full_quantity"] == 6  # fijar a mano = nuevo 100 %
    r = client.patch(f"/api/items/{item['id']}", json={"notes": "x", "quantity": 6})
    assert r.json()["full_quantity"] == 6
    r = client.post(f"/api/items/{item['id']}/adjust", json={"delta": -4.5})  # 1.5 <= 1.5
    assert len(_list(client)) == 1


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
    item = _item(client, name="Café", quantity=10, low_alert=None, unit="unit")
    client.post("/api/shopping", json={"name": "Café"})
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": 1})
    [entry] = _list(client)
    assert entry["name"] == "Café" and entry["auto"] is False


def test_purchase_restocks_linked_item(client):
    item = _item(client, quantity=2)
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -2})
    entry = _list(client)[0]  # sugerido: completo 2 - 0 = 2
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={})
    assert r.status_code == 200
    assert r.json()["added"] == 2 and r.json()["item"]["quantity"] == 2
    assert _list(client) == []
    assert client.get(f"/api/items/{item['id']}").json()["quantity"] == 2


def test_purchase_custom_quantity_still_low_readds(client):
    item = _item(client, quantity=8)
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -8})
    entry = _list(client)[0]
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={"quantity": 1})
    assert r.json()["item"]["quantity"] == 1
    [again] = _list(client)  # 1 <= 50 % de 8: sigue bajo
    assert again["auto"] and again["quantity"] == 7  # nueva sugerencia: 8 - 1


def test_purchase_free_text_just_removes(client):
    entry = client.post("/api/shopping", json={"name": "Pan"}).json()
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={})
    assert r.json() == {"entry": entry, "item": None, "added": 0, "created": False}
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


# ---- Lotes (mismo nombre = mismo producto, cada lote con su fecha de compra) ----


def test_purchase_before_running_out_creates_dated_lot(client):
    item = _item(client, quantity=4)  # aviso 50 % → 2
    [product] = client.get("/api/products").json()
    client.patch(f"/api/products/{product['id']}", json={"expiry_days": 6})
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -3})  # queda 1: bajo
    entry = _list(client)[0]
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={}).json()
    assert r["created"] is True and r["added"] == 3
    lot = r["item"]
    assert lot["id"] != item["id"] and lot["quantity"] == 3 and lot["name"] == "Leche"
    assert lot["added_on"] and lot["expiry_date"]  # caducidad desde la vida útil del catálogo
    assert client.get(f"/api/items/{item['id']}").json()["quantity"] == 1  # el viejo sigue
    assert _list(client) == []  # 1 + 3 = 4 > 2: el producto ya no está bajo


def test_purchase_when_empty_refills_same_lot(client):
    item = _item(client, quantity=2)
    client.post(f"/api/items/{item['id']}/adjust", json={"delta": -2})
    entry = _list(client)[0]
    r = client.post(f"/api/shopping/{entry['id']}/purchase", json={}).json()
    assert r["created"] is False and r["item"]["id"] == item["id"]


def test_low_alert_counts_all_lots(client):
    old = _item(client, quantity=2)  # aviso 50 %
    client.post(f"/api/items/{old['id']}/adjust", json={"delta": -2})
    assert len(_list(client)) == 1
    new = _item(client, name="leche", quantity=2)  # otro lote (sin mayúsculas = mismo producto)
    assert _list(client) == []  # 0 + 2 > 1
    client.post(f"/api/items/{old['id']}/adjust", json={"delta": 1})
    assert _list(client) == []  # ajustar el lote viejo no lo devuelve a la lista
    # Borrar el lote con existencias deja el producto bajo → vuelve a la lista (lote restante).
    client.post(f"/api/items/{old['id']}/adjust", json={"delta": -1})
    client.delete(f"/api/items/{new['id']}")
    [entry] = _list(client)
    assert entry["item_id"] == old["id"] and entry["auto"]


def test_delete_lot_moves_entry_to_remaining_lot(client):
    a = _item(client, name="Café", quantity=5, unit="unit")
    b = _item(client, name="Café", quantity=5, unit="unit")
    e = client.post("/api/shopping", json={"name": "café"}).json()
    assert e["item_id"] == b["id"]  # se vincula al lote más reciente
    client.delete(f"/api/items/{b['id']}")
    [entry] = _list(client)
    assert entry["item_id"] == a["id"] and not entry["auto"]


def test_undo_delete_keeps_lot_date(client):
    item = _item(client, quantity=1)
    client.delete(f"/api/items/{item['id']}")
    r = client.post(
        "/api/items",
        json={"name": "Leche", "quantity": 1, "full_quantity": 1, "added_on": "2026-01-02"},
    )
    assert r.json()["added_on"] == "2026-01-02"


def test_purchase_all_buys_every_entry_in_one_go(client):
    a = _item(client, name="Leche", quantity=0)  # sin 100 % previo: sugiere un paso (0,5 l)
    _item(client, name="Huevos", quantity=0, unit="unit")
    client.post("/api/shopping", json={"name": "Pan"})
    assert len(_list(client)) == 3
    r = client.post("/api/shopping/purchase-all")
    assert r.status_code == 200, r.text
    results = r.json()["results"]
    assert {x["entry"]["name"] for x in results} == {"Leche", "Huevos", "Pan"}
    assert _list(client) == []
    leche = next(x for x in results if x["entry"]["name"] == "Leche")
    assert leche["item"]["id"] == a["id"] and leche["added"] == 0.5 and not leche["created"]
    pan = next(x for x in results if x["entry"]["name"] == "Pan")
    assert pan["item"] is None and pan["added"] == 0


def test_orphan_free_text_entry_links_on_new_lot(client):
    """Borrar el último lote deja la entrada manual como texto libre; un alta posterior la vincula
    en vez de crear otra entrada automática."""
    item = _item(client, quantity=1, low_alert=0)
    client.post("/api/shopping", json={"name": "leche", "quantity": 2})  # manual, vinculada
    client.delete(f"/api/items/{item['id']}")
    [orphan] = _list(client)
    assert orphan["item_id"] is None
    new = _item(client, quantity=0, low_alert=0)  # agotado → sería entrada auto
    [entry] = _list(client)
    assert entry["id"] == orphan["id"] and entry["item_id"] == new["id"]
    assert entry["auto"] is False and entry["quantity"] == 2


def test_orphan_free_text_entry_links_by_alias(client):
    old = _item(client, quantity=1)
    client.delete(f"/api/items/{old['id']}")  # queda en el catálogo, sin lotes
    [orphan] = [client.post("/api/shopping", json={"name": "Semidesnatada"}).json()]
    pid = client.get("/api/products").json()[0]["id"]
    client.patch(f"/api/products/{pid}", json={"aliases": ["Semidesnatada"]})
    new = _item(client, quantity=0, low_alert=0)
    [entry] = _list(client)
    assert entry["id"] == orphan["id"] and entry["item_id"] == new["id"]
