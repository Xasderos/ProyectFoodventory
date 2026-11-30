"""Recetas predeterminadas: fichero válido, ingredientes del catálogo, sincronía y favoritas."""

from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app
from app.services import defaults, recipes


def test_builtin_recipes_parse_and_use_catalog_names():
    data = recipes.builtin()
    assert len(data) >= 40
    names = {defaults.key_of(p.name) for p in defaults.products()}
    for r in data:
        assert r["servings"] > 0 and r["ingredients"] and r["steps"], r["name"]
        for ing in r["ingredients"]:
            for n in [ing["name"], *ing["alts"]]:  # nombre exacto del catálogo
                assert defaults.key_of(n) in names, f"{r['name']}: {n}"


def test_parse_basic_and_alternatives():
    [r] = recipes.parse("## X | 2 | - | Cat\nLeche / Leche entera | 1,5 l\nSal\n> Paso")
    assert r["minutes"] is None and r["steps"] == ["Paso"]
    assert r["ingredients"][0] == {
        "name": "Leche",
        "alts": ["Leche entera"],
        "quantity": 1.5,
        "unit": "l",
    }
    assert r["ingredients"][1]["quantity"] is None


def _db(client) -> Session:
    return next(app.dependency_overrides[get_db]())


def test_sync_keeps_favorites_and_api(client):
    db = _db(client)
    recipes.sync_builtin(db)
    db.commit()
    listed = client.get("/api/recipes").json()
    assert len(listed) == len(recipes.builtin())
    rid = listed[0]["id"]
    assert client.patch(f"/api/recipes/{rid}", json={"favorite": True}).json()["favorite"]
    recipes.sync_builtin(db)  # al volver a arrancar no se pierde
    db.commit()
    again = {r["id"]: r for r in client.get("/api/recipes").json()}
    assert again[rid]["favorite"] and len(again) == len(listed)
    assert client.patch("/api/recipes/9999", json={"favorite": True}).status_code == 404


def _own(**kw):
    return {
        "name": "Tostada de la casa",
        "servings": 2,
        "minutes": 5,
        "category": " Desayunos ",
        "ingredients": [
            {"name": " Pan ", "alts": ["Pan de molde", " "], "quantity": 100},
            {"name": "Sal", "quantity": None, "unit": "g"},
        ],
        "steps": ["Tostar", "  "],
        **kw,
    }


def test_own_recipe_crud(client):
    r = client.post("/api/recipes", json=_own())
    assert r.status_code == 201
    body = r.json()
    assert body["builtin"] is False and body["category"] == "Desayunos"
    assert body["ingredients"][0] == {
        "name": "Pan",
        "alts": ["Pan de molde"],
        "quantity": 100,
        "unit": "unit",
    }
    assert body["ingredients"][1]["unit"] is None and body["steps"] == ["Tostar"]
    rid = body["id"]
    assert client.post("/api/recipes", json=_own(name="tostada DE LA CASA")).status_code == 409
    assert client.post("/api/recipes", json=_own(ingredients=[])).status_code == 422
    put = client.put(f"/api/recipes/{rid}", json=_own(name="Tostada nueva", servings=3))
    assert put.json()["name"] == "Tostada nueva" and put.json()["servings"] == 3
    assert client.delete(f"/api/recipes/{rid}").status_code == 204
    assert client.delete(f"/api/recipes/{rid}").status_code == 404


def test_edit_builtin_becomes_own_and_survives_sync(client):
    db = _db(client)
    recipes.sync_builtin(db)
    db.commit()
    first = client.get("/api/recipes").json()[0]
    total = len(recipes.builtin())
    edited = client.put(f"/api/recipes/{first['id']}", json=_own(name="Mi versión")).json()
    assert edited["builtin"] is False
    recipes.sync_builtin(db)  # no vuelve la original ni pisa la editada
    db.commit()
    listed = client.get("/api/recipes").json()
    assert len(listed) == total and any(r["name"] == "Mi versión" for r in listed)
    assert client.delete(f"/api/recipes/{first['id']}").status_code == 204
    recipes.sync_builtin(db)  # borrada la editada, vuelve la predeterminada
    db.commit()
    names = {r["name"] for r in client.get("/api/recipes").json()}
    assert first["name"] in names and "Mi versión" not in names


def test_delete_builtin_hides_and_restores(client):
    db = _db(client)
    recipes.sync_builtin(db)
    db.commit()
    a, b = client.get("/api/recipes").json()[:2]
    client.patch(f"/api/recipes/{a['id']}", json={"favorite": True})
    assert client.delete(f"/api/recipes/{a['id']}").status_code == 204
    assert client.delete(f"/api/recipes/{b['id']}").status_code == 204
    recipes.sync_builtin(db)  # al arrancar siguen ocultas, sin duplicarse
    db.commit()
    listed = client.get("/api/recipes").json()
    assert len(listed) == len(recipes.builtin())
    assert sum(r["hidden"] for r in listed) == 2
    assert client.post("/api/recipes", json=_own(name=a["name"])).status_code == 409
    [r] = client.post("/api/recipes/restore", json={"ids": [a["id"]]}).json()
    assert r["id"] == a["id"] and r["favorite"]
    assert len(client.post("/api/recipes/restore", json={}).json()) == 1
    assert not any(r["hidden"] for r in client.get("/api/recipes").json())
