"""Catálogo predeterminado (app/data/catalog_es.txt): datos válidos, carga sin pisar al usuario,
quitar solo lo no tocado y siembra única."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import HOME_LOCATIONS, Meta, Product
from app.services import defaults
from app.services.defaults import _loose


def test_data_file_is_valid_and_has_no_duplicates():
    ps = defaults.products()
    assert len(ps) >= 300
    seen: dict[str, str] = {}
    for p in ps:
        assert p.category and p.quantity > 0
        for n in [p.name, *p.aliases]:
            for k in _loose(n):
                assert seen.setdefault(k, p.name) == p.name, f"«{n}» ({p.name}) choca con {seen[k]}"


def test_load_skips_user_products_and_conflicting_aliases(client):
    mine = client.post("/api/products", json={"name": "platano", "aliases": ["Cola Cao"]}).json()
    ids = client.post("/api/products/defaults").json()["ids"]
    assert len(ids) == len(defaults.products()) - 1  # «Plátano» ya era del usuario
    products = {p["name"]: p for p in client.get("/api/products").json()}
    assert "Plátano" not in products and products["platano"]["builtin"] is False
    assert "Cola Cao" not in products["Cacao en polvo"]["aliases"]
    assert products["Leche entera"]["builtin"] and products["Leche entera"]["expiry_days"] == 75
    # recargar no duplica
    assert client.post("/api/products/defaults").json()["ids"] == []
    assert mine["id"] in {p["id"] for p in products.values()}


def test_touched_defaults_become_user_products(client):
    client.post("/api/products/defaults")
    by = {p["name"]: p for p in client.get("/api/products").json()}
    client.patch(f"/api/products/{by['Pan']['id']}", json={"quantity": 2})
    item = client.post("/api/items", json={"name": "Huevos", "quantity": 12}).json()
    assert item["name"] == "Huevos"
    removed = client.post("/api/products/defaults/remove", json={}).json()["removed"]
    assert removed == len(by) - 2
    left = {p["name"]: p for p in client.get("/api/products").json()}
    assert set(left) == {"Pan", "Huevos"} and not any(p["builtin"] for p in left.values())


def test_undo_load_removes_only_those_ids(client):
    first = client.post("/api/products/defaults").json()["ids"]
    client.post("/api/products/defaults/remove", json={"ids": first[:5]})
    assert len(client.get("/api/products").json()) == len(first) - 5


def test_alias_from_defaults_joins_product(client):
    client.post("/api/products/defaults")
    item = client.post("/api/items", json={"name": "Nocilla", "quantity": 1}).json()
    assert item["name"] == "Crema de cacao"


def test_seed_once():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        assert defaults.seed_once(db) == len(defaults.products())
        defaults.remove(db)
        db.commit()
        assert defaults.seed_once(db) is None  # quitado por el usuario: no vuelve
        assert db.query(Product).count() == 0


def test_home_defaults_seeded_once_on_existing_db():
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        db.add(Meta(key=defaults.SEED_KEY, value="0"))  # sembrada antes de existir el hogar
        db.commit()
        assert defaults.seed_once(db) == len(defaults.home_products())
        assert defaults.seed_once(db) is None
        papel = db.query(Product).filter_by(name="Papel de cocina").one()
        assert papel.location in HOME_LOCATIONS and papel.builtin
