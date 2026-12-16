"""Compras sugeridas por la media semanal de consumo (no entran solas en la lista)."""

from datetime import timedelta

from app.config import today
from app.db import get_db
from app.main import app
from app.models import Consumption


def _history(name, unit, *entries):
    """Filas de consumo en el pasado: (días atrás, cantidad[, source])."""
    db = next(app.dependency_overrides[get_db]())
    for days, qty, *src in entries:
        db.add(
            Consumption(
                name=name,
                quantity=qty,
                unit=unit,
                source=src[0] if src else "button",
                consumed_on=today() - timedelta(days=days),
            )
        )
    db.commit()


def _sugg(client):
    r = client.get("/api/shopping/suggestions")
    assert r.status_code == 200, r.text
    return {s["name"]: s for s in r.json()}


def test_suggests_when_stock_below_weekly_average(client):
    client.post("/api/items", json={"name": "Leche", "quantity": 1, "unit": "l"})
    # 4 semanas, 3 l por semana → media 3 l; queda 1 l → faltan 2 l
    _history("Leche", "l", (1, 3), (8, 3), (15, 3), (22, 3), (27, 0.001))
    s = _sugg(client)["Leche"]
    assert s["unit"] == "l" and s["stock"] == 1
    assert 2.5 < s["weekly"] <= 3.1 and s["quantity"] >= 1.5
    assert client.get("/api/shopping").json() == []  # no se añade sola


def test_no_suggestion_if_enough_stock_one_off_or_waste(client):
    client.post("/api/items", json={"name": "Arroz", "quantity": 5, "unit": "kg"})
    _history("Arroz", "kg", (1, 1), (8, 1))  # queda de sobra
    _history("Turrón", "unit", (2, 3))  # solo una semana
    _history("Yogur", "unit", (2, 6, "waste"), (9, 6, "waste"))  # tirado no cuenta
    assert _sugg(client) == {}


def test_rounds_up_to_catalog_package_and_skips_listed(client):
    client.post("/api/products", json={"name": "Huevos", "quantity": 12, "unit": "unit"})
    _history("Huevos", "unit", (1, 6), (8, 6))
    _history("Pan", "unit", (1, 2), (8, 2))
    s = _sugg(client)
    assert s["Huevos"]["quantity"] == 12 and s["Huevos"]["stock"] == 0
    client.post("/api/shopping", json={"name": "Pan"})
    assert "Pan" not in _sugg(client)


def test_dismiss_and_undo(client):
    _history("Café", "g", (1, 250), (8, 250))
    assert (
        client.post("/api/shopping/suggestions/dismiss", json={"name": "café"}).status_code == 204
    )
    assert "Café" not in _sugg(client)
    client.post("/api/shopping/suggestions/undismiss", json={"name": "Café"})
    assert _sugg(client)["Café"]["quantity"] % 50 == 0
