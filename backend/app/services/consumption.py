"""Historial de consumo (tabla consumption) desde el inventario. Sin commit (lo hace el router).

- − de las tarjetas (adjust con track): se suma a la fila «button» de hoy de ese lote (una por lote
  y día). Un + el mismo día la descuenta primero: corregir un toque no cuenta como consumo.
- «Tirado» (caducado): fila «waste» con lo que tenía el lote; su deshacer la borra.
- Gastar por voz: routers/consumption.py (filas «voice», con su propio deshacer).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import today
from app.models import Consumption, ConsumptionSource, Item


def _today_row(db: Session, item: Item, source: ConsumptionSource) -> Consumption | None:
    stmt = select(Consumption).where(
        Consumption.item_id == item.id,
        Consumption.source == source,
        Consumption.consumed_on == today(),
    )
    return db.scalar(stmt.order_by(Consumption.id.desc()).limit(1))


def track_adjust(db: Session, item: Item, change: float) -> None:
    """Cambio real de cantidad por +/− (change < 0 = gastado)."""
    row = _today_row(db, item, ConsumptionSource.button)
    if change < 0:
        if row is None:
            row = Consumption(
                item_id=item.id, name=item.name, quantity=0, unit=item.unit, source="button"
            )
            db.add(row)
        row.quantity = round(row.quantity - change, 3)
    elif row is not None:
        row.quantity = round(row.quantity - change, 3)
        if row.quantity <= 0:
            db.delete(row)


def last_spent_today(db: Session, lots: list[Item]) -> Consumption | None:
    """Último − de hoy (fila «button») de alguno de esos lotes: un + lo corrige antes de comprar."""
    stmt = select(Consumption).where(
        Consumption.item_id.in_([i.id for i in lots]),
        Consumption.source == ConsumptionSource.button,
        Consumption.consumed_on == today(),
        Consumption.quantity > 0,
    )
    return db.scalar(stmt.order_by(Consumption.id.desc()).limit(1))


def move_rows(db: Session, src: Item, dst: Item) -> None:
    """Al fusionar lotes, su historial pasa al que queda (el − de hoy se sigue pudiendo corregir)."""
    for row in db.scalars(select(Consumption).where(Consumption.item_id == src.id)):
        row.item_id = dst.id


def log_waste(db: Session, item: Item, qty: float) -> None:
    db.add(
        Consumption(item_id=item.id, name=item.name, quantity=qty, unit=item.unit, source="waste")
    )


def undo_waste(db: Session, item: Item) -> None:
    row = _today_row(db, item, ConsumptionSource.waste)
    if row is not None:
        db.delete(row)
