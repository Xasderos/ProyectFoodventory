"""Lista de la compra: /api/shopping."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Item, ShoppingItem
from app.schemas import PurchaseIn, PurchaseOut, ShoppingCreate, ShoppingRead, ShoppingUpdate
from app.services import shopping as svc

router = APIRouter(prefix="/api/shopping", tags=["shopping"])
DB = Annotated[Session, Depends(get_db)]


def _get_or_404(db: Session, entry_id: int) -> ShoppingItem:
    entry = db.get(ShoppingItem, entry_id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entrada no encontrada")
    return entry


@router.get("", response_model=list[ShoppingRead])
def list_entries(db: DB):
    return db.scalars(select(ShoppingItem).order_by(ShoppingItem.created_at, ShoppingItem.id)).all()


@router.post("", response_model=ShoppingRead, status_code=status.HTTP_201_CREATED)
def add_entry(data: ShoppingCreate, db: DB):
    """Añade a la lista. Si se vincula a un producto (por item_id o por nombre igual) y ya tiene
    entrada, se reutiliza esa (actualizando la cantidad si se envía) en vez de duplicar."""
    item = db.get(Item, data.item_id) if data.item_id else svc.find_item_by_name(db, data.name)
    if data.item_id and item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Producto no encontrado")

    lots = svc.lots_of(db, item.name) if item else []
    entry = svc.entry_for(db, lots) if item else None
    if entry is None:
        entry = ShoppingItem(
            name=item.name if item else data.name,
            item_id=item.id if item else None,
            quantity=data.quantity
            if data.quantity is not None
            else (svc.suggested_quantity(lots) if item else None),
        )
        db.add(entry)
    elif data.quantity is not None:
        entry.quantity = data.quantity
    db.commit()
    db.refresh(entry)
    return entry


@router.patch("/{entry_id}", response_model=ShoppingRead)
def update_entry(entry_id: int, data: ShoppingUpdate, db: DB):
    entry = _get_or_404(db, entry_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(entry, k, v)
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(entry_id: int, db: DB):
    db.delete(_get_or_404(db, entry_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{entry_id}/purchase", response_model=PurchaseOut)
def purchase(entry_id: int, data: PurchaseIn, db: DB):
    """Marcar como comprado: retira la entrada y, si está vinculada, añade lo comprado al
    inventario (lote nuevo con fecha de hoy, o repone el lote si estaba agotado; ver
    svc.restock). Si tras reponer sigue "bajo", sync_item vuelve a añadirlo (auto)."""
    entry = _get_or_404(db, entry_id)
    qty = data.quantity if data.quantity is not None else entry.quantity
    item = db.get(Item, entry.item_id) if entry.item_id else None
    db.delete(entry)
    db.flush()
    added, created = 0.0, False
    if item and qty:
        item, created = svc.restock(db, item, qty)
        added = qty
    elif item:
        svc.sync_item(db, item)
    db.commit()
    if item:
        db.refresh(item)
    return PurchaseOut(item=item, added=added, created=created)
