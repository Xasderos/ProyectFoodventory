"""Lista de la compra: /api/shopping."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Item, ShoppingItem
from app.schemas import (
    PurchaseAllOut,
    PurchaseIn,
    PurchaseOut,
    ShoppingCreate,
    ShoppingRead,
    ShoppingUpdate,
    SuggestionDismiss,
    SuggestionRead,
)
from app.services import catalog
from app.services import shopping as svc
from app.services import suggestions as sugg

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


@router.get("/suggestions", response_model=list[SuggestionRead])
def list_suggestions(db: DB):
    """Compras sugeridas (media semanal de consumo); no tocan la lista hasta que se aceptan."""
    out = sugg.suggestions(db)
    db.commit()  # limpia descartes vencidos
    return out


@router.post("/suggestions/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_suggestion(data: SuggestionDismiss, db: DB):
    """«Ahora no»: no se vuelve a sugerir en sugg.DISMISS_DAYS días."""
    sugg.dismiss(db, data.name)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/suggestions/undismiss", status_code=status.HTTP_204_NO_CONTENT)
def undismiss_suggestion(data: SuggestionDismiss, db: DB):
    """Deshacer «Ahora no»."""
    sugg.undismiss(db, data.name)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", response_model=ShoppingRead, status_code=status.HTTP_201_CREATED)
def add_entry(data: ShoppingCreate, db: DB):
    """Añade a la lista. Si se vincula a un producto (por item_id o por nombre igual / alias) y ya
    tiene entrada, se reutiliza esa (actualizando la cantidad si se envía) en vez de duplicar.
    Sin lotes en casa: entrada sin vincular, con la cantidad habitual del catálogo si lo está."""
    name = catalog.canonical(db, data.name)  # alias → nombre del producto
    item = db.get(Item, data.item_id) if data.item_id else svc.find_item_by_name(db, name)
    if data.item_id and item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Producto no encontrado")

    lots = svc.lots_of(db, item.name) if item else []
    entry = svc.entry_for(db, lots) if item else svc.unlinked_entry(db, name)
    if entry is None:
        # Sin lotes en casa pero en el catálogo: cantidad habitual (al comprar se crea el lote).
        product = None if item else catalog.find(db, name)
        suggested = (
            svc.suggested_quantity(lots)
            if item
            else (product.quantity or None if product else None)
        )
        entry = ShoppingItem(
            name=item.name if item else name,
            item_id=item.id if item else None,
            quantity=data.quantity if data.quantity is not None else suggested,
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


@router.post("/purchase-all", response_model=PurchaseAllOut)
def purchase_all(db: DB):
    """«Comprar todo»: marca como comprada cada entrada de la lista, en una transacción. Devuelve,
    por entrada, lo necesario para deshacer (la entrada tal cual estaba + lo añadido)."""
    entries = db.scalars(select(ShoppingItem).order_by(ShoppingItem.id)).all()
    results = []
    for entry in entries:
        snapshot = ShoppingRead.model_validate(entry)
        item, added, created = svc.purchase(db, entry, None)
        results.append((snapshot, item, added, created))
    db.commit()
    out = []
    for snapshot, item, added, created in results:
        if item:
            db.refresh(item)
        out.append(PurchaseOut(entry=snapshot, item=item, added=added, created=created))
    return PurchaseAllOut(results=out)


@router.post("/{entry_id}/purchase", response_model=PurchaseOut)
def purchase(entry_id: int, data: PurchaseIn, db: DB):
    """Marcar como comprado: retira la entrada y, si está vinculada, añade lo comprado al
    inventario (lote nuevo con fecha de hoy, o repone el lote si estaba agotado; ver
    svc.restock). Si tras reponer sigue "bajo", sync_item vuelve a añadirlo (auto)."""
    entry = _get_or_404(db, entry_id)
    snapshot = ShoppingRead.model_validate(entry)
    item, added, created = svc.purchase(db, entry, data.quantity)
    db.commit()
    if item:
        db.refresh(item)
    return PurchaseOut(entry=snapshot, item=item, added=added, created=created)
