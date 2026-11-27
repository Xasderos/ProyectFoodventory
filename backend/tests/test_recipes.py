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
