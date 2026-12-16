"""Compras sugeridas: lo que se gasta cada semana (media del historial de consumo, sin «Tirado») y
no llega a cubrir una semana con lo que queda en casa. NO se añaden solas a la lista: el usuario las
acepta (POST /api/shopping normal) o las descarta («Ahora no» → oculta DISMISS_DAYS días).

- Ventana: WINDOW_WEEKS semanas. Media = gastado / semanas desde el primer consumo registrado (de
  cualquier producto, mín. 1): un producto gastado una sola vez en 2 meses da una media baja.
- Solo productos gastados en ≥ MIN_ACTIVE_WEEKS semanas distintas (lun–dom): evita caprichos.
- Cantidades por familia de unidad (ud / masa / volumen) en unidad base; se devuelve en la unidad
  del lote más reciente, si no la del catálogo, si no la del último consumo.
- Cantidad sugerida = lo que falta para una semana, redondeado ↑ a envases de la cantidad habitual
  del catálogo (si es compatible) o a ud entera / 50 g·ml / 0,1 kg·l.
"""

import math
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import today
from app.models import Consumption, ConsumptionSource, ShoppingItem, SuggestionDismissal, Unit
from app.services import catalog
from app.services.shopping import lots_of

WINDOW_WEEKS = 8
MIN_ACTIVE_WEEKS = 2
DISMISS_DAYS = 7

_BASE: dict[Unit, tuple[str, float]] = {
    Unit.unit: ("unit", 1),
    Unit.g: ("mass", 1),
    Unit.kg: ("mass", 1000),
    Unit.ml: ("volume", 1),
    Unit.l: ("volume", 1000),
}


def _family(unit: Unit) -> str:
    return _BASE[Unit(unit)][0]


def _to_base(q: float, unit: Unit) -> float:
    return q * _BASE[Unit(unit)][1]


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _round_up(base: float, unit: Unit, package: float | None) -> float:
    """Cantidad (unidad base) → unidad `unit`, redondeada hacia arriba."""
    if package:
        base = math.ceil(base / package - 1e-9) * package
    q = base / _BASE[unit][1]
    if not package:
        step = {Unit.unit: 1, Unit.g: 50, Unit.ml: 50, Unit.kg: 0.1, Unit.l: 0.1}[unit]
        q = math.ceil(q / step - 1e-9) * step
    return round(q, 3)


def _on_list(db: Session) -> set[str]:
    keys = set()
    for e in db.scalars(select(ShoppingItem)):
        keys.add(catalog.key_of(e.name))
        keys.add(catalog.key_of(catalog.canonical(db, e.name)))
    return keys


def suggestions(db: Session) -> list[dict]:
    now = today()
    db.execute(delete(SuggestionDismissal).where(SuggestionDismissal.until < now))
    dismissed = {d.key for d in db.scalars(select(SuggestionDismissal))}
    on_list = _on_list(db)

    since = _monday(now) - timedelta(weeks=WINDOW_WEEKS - 1)
    rows = db.scalars(
        select(Consumption)
        .where(Consumption.consumed_on >= since, Consumption.source != ConsumptionSource.waste)
        .order_by(Consumption.id)
    ).all()
    if not rows:
        return []
    first = min(r.consumed_on for r in rows)
    weeks = max(1.0, ((now - first).days + 1) / 7)

    by_key: dict[str, list[Consumption]] = {}
    for r in rows:
        by_key.setdefault(catalog.key_of(r.name), []).append(r)

    out = []
    for key, group in by_key.items():
        if key in dismissed or key in on_list:
            continue
        last = group[-1]
        family = _family(last.unit)
        group = [r for r in group if _family(r.unit) == family]
        if len({_monday(r.consumed_on) for r in group}) < MIN_ACTIVE_WEEKS:
            continue
        avg = sum(_to_base(r.quantity, r.unit) for r in group) / weeks
        lots = [i for i in lots_of(db, last.name) if _family(i.unit) == family]
        stock = sum(_to_base(i.quantity, i.unit) for i in lots)
        if avg <= 0 or stock >= avg:
            continue
        product = catalog.find(db, last.name)
        compatible = product is not None and _family(product.unit) == family
        unit = Unit(lots[-1].unit if lots else product.unit if compatible else last.unit)
        package = (
            _to_base(product.quantity, product.unit) if compatible and product.quantity else None
        )
        factor = _BASE[unit][1]
        out.append(
            {
                "name": lots[-1].name if lots else product.name if product else last.name,
                "quantity": _round_up(avg - stock, unit, package),
                "unit": unit,
                "weekly": round(avg / factor, 3),
                "stock": round(stock / factor, 3),
                "active_weeks": len({_monday(r.consumed_on) for r in group}),
                "cover": stock / avg,  # fracción de semana cubierta (orden)
            }
        )
    out.sort(key=lambda s: (s["cover"], s["name"].casefold()))
    return out


def dismiss(db: Session, name: str) -> None:
    key = catalog.key_of(catalog.canonical(db, name))
    row = db.get(SuggestionDismissal, key) or SuggestionDismissal(key=key)
    row.until = today() + timedelta(days=DISMISS_DAYS - 1)
    db.add(row)


def undismiss(db: Session, name: str) -> None:
    row = db.get(SuggestionDismissal, catalog.key_of(catalog.canonical(db, name)))
    if row is not None:
        db.delete(row)
