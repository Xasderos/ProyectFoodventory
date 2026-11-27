"""Historial de consumo: /api/consumption. Gastar desde aquí descuenta de los lotes Y lo guarda
(de momento lo usa el «gastar por voz»); /undo lo devuelve a los lotes y borra el registro."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.config import today
from app.db import get_db
from app.models import Consumption, Item
from app.schemas import ConsumeIn, ConsumeOut, ConsumeUndo, ConsumptionRead, ItemRead
from app.services import shopping

router = APIRouter(prefix="/api/consumption", tags=["consumption"])
DB = Annotated[Session, Depends(get_db)]


def _sync(db: Session, items: dict[int, Item]) -> list[Item]:
    """sync_item de cada lote tocado; el histórico puede borrar alguno (se omite)."""
    alive = []
    for item in items.values():
        if inspect(item).deleted or inspect(item).was_deleted:
            continue
        shopping.sync_item(db, item)
        alive.append(item)
    return [i for i in alive if not inspect(i).was_deleted]


@router.get("", response_model=list[ConsumptionRead])
def list_consumption(db: DB, days: Annotated[int, Query(ge=1, le=3650)] = 30):
    since = today() - timedelta(days=days - 1)
    stmt = select(Consumption).where(Consumption.consumed_on >= since)
    return db.scalars(stmt.order_by(Consumption.id.desc())).all()


@router.post("", response_model=ConsumeOut)
def consume(data: ConsumeIn, db: DB):
    """Resta de cada lote lo pedido (como mucho lo que tiene) y lo apunta en el historial."""
    items: dict[int, Item] = {}
    entries = []
    for lot in data.lots:
        item = db.get(Item, lot.item_id)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Producto no encontrado")
        take = round(min(lot.quantity, item.quantity), 3)
        if take <= 0:
            continue
        item.quantity = round(item.quantity - take, 3)
        items[item.id] = item
        entries.append(
            Consumption(
                item_id=item.id, name=item.name, quantity=take, unit=item.unit, source=data.source
            )
        )
    db.add_all(entries)
    alive = _sync(db, items)
    db.commit()
    return ConsumeOut(
        items=[ItemRead.model_validate(i) for i in alive],
        entries=[ConsumptionRead.model_validate(e) for e in entries],
    )


@router.post("/undo", response_model=list[ItemRead])
def undo(data: ConsumeUndo, db: DB):
    """«Deshacer»: devuelve lo gastado a sus lotes (si siguen existiendo) y borra el registro."""
    items: dict[int, Item] = {}
    for c in db.scalars(select(Consumption).where(Consumption.id.in_(data.ids))):
        item = db.get(Item, c.item_id) if c.item_id else None
        if item is not None:
            item.quantity = round(item.quantity + c.quantity, 3)
            items[item.id] = item
        db.delete(c)
    alive = _sync(db, items)
    db.commit()
    return alive
