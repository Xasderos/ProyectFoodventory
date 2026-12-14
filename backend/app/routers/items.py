"""CRUD de inventario: /api/items. Todo cambio de un Item pasa por shopping.sync_item();
alta y edición actualizan además el catálogo (catalog.remember)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import today
from app.db import get_db
from app.models import Item, Location
from app.schemas import (
    ExpiredResolve,
    ExpiredRestore,
    ItemAdd,
    ItemAddOut,
    ItemCreate,
    ItemMove,
    ItemOpen,
    ItemRead,
    ItemUpdate,
    OpenOut,
    QuantityAdjust,
)
from app.services import catalog, consumption, shopping

router = APIRouter(prefix="/api/items", tags=["items"])
DB = Annotated[Session, Depends(get_db)]


def _get_or_404(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Producto no encontrado")
    return item


@router.get("", response_model=list[ItemRead])
def list_items(
    db: DB,
    location: Location | None = None,
    q: Annotated[str | None, Query(description="Búsqueda por nombre/categoría")] = None,
):
    if shopping.expire_lots(db):  # lo caducado pasa a agotado antes de mostrarlo
        db.commit()
    stmt = select(Item)
    if location:
        stmt = stmt.where(Item.location == location)
    if q and (q := q.strip()):
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            func.lower(Item.name).like(like)
            | func.lower(func.coalesce(Item.category, "")).like(like)
        )
    # Primero lo que caduca antes (sin fecha al final), luego alfabético.
    stmt = stmt.order_by(Item.expiry_date.is_(None), Item.expiry_date, func.lower(Item.name))
    return db.scalars(stmt).all()


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(data: ItemCreate, db: DB):
    item = Item(**data.model_dump(exclude={"full_quantity", "added_on"}))
    item.name = catalog.canonical(db, item.name)  # un alias = el mismo producto
    if data.added_on:  # "Deshacer" un borrado conserva la fecha del lote
        item.added_on = data.added_on
    item.full_quantity = max(data.full_quantity or 0, data.quantity)
    db.add(item)
    shopping.sync_item(db, item)
    if data.full_quantity is None:  # no al "Deshacer" un borrado
        catalog.remember(db, item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: int, db: DB):
    return _get_or_404(db, item_id)


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(item_id: int, data: ItemUpdate, db: DB):
    item = _get_or_404(db, item_id)
    changes = data.model_dump(exclude_unset=True, exclude={"update_catalog"})
    # Fijar la cantidad a mano = nuevo "stock completo" (referencia de los avisos en %).
    if "quantity" in changes and changes["quantity"] != item.quantity:
        item.full_quantity = changes["quantity"]
    if "name" in changes:
        changes["name"] = catalog.canonical(db, changes["name"])
    for k, v in changes.items():
        setattr(item, k, v)
    shopping.sync_item(db, item)
    if data.update_catalog:
        catalog.remember(db, item)
    db.commit()
    db.refresh(item)
    return item


@router.post("/{item_id}/adjust", response_model=ItemRead)
def adjust_quantity(item_id: int, data: QuantityAdjust, db: DB):
    item = _get_or_404(db, item_id)
    before = item.quantity
    item.quantity = max(0.0, round(before + data.delta, 3))
    if data.track and (change := round(item.quantity - before, 3)):
        consumption.track_adjust(db, item, change)
    shopping.sync_item(db, item)
    db.commit()
    db.refresh(item)
    return item


@router.post("/{item_id}/resolve-expired", response_model=ItemRead)
def resolve_expired(item_id: int, data: ExpiredResolve, db: DB):
    item = _get_or_404(db, item_id)
    if item.expired_qty is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El lote no está marcado como caducado")
    if data.keep:
        item.quantity, item.expiry_date = item.expired_qty, None
    else:
        consumption.log_waste(db, item, item.expired_qty)
    item.expired_qty = None
    shopping.sync_item(db, item)
    db.commit()
    db.refresh(item)
    return item


@router.post("/{item_id}/restore-expired", response_model=ItemRead)
def restore_expired(item_id: int, data: ExpiredRestore, db: DB):
    """«Deshacer» de resolve-expired: el lote vuelve a quedar agotado con el aviso «Caducado»."""
    item = _get_or_404(db, item_id)
    consumption.undo_waste(db, item)
    item.quantity, item.expiry_date, item.expired_qty = 0, data.expiry_date, data.expired_qty
    shopping.sync_item(db, item)  # lo mantiene marcado solo si la fecha ya ha pasado
    db.commit()
    db.refresh(item)
    return item


@router.post("/{item_id}/open", response_model=OpenOut)
def open_item(item_id: int, data: ItemOpen, db: DB):
    """«Abrir» (fecha; en lotes de varias ud solo una), cambiar la fecha o cerrar (null). Sin
    catálogo."""
    item = _get_or_404(db, item_id)
    items, removed = shopping.open_lot(db, item, data.opened_on)
    db.commit()
    for i in items:
        db.refresh(i)
    return OpenOut(items=items, removed=removed)


@router.post("/{item_id}/add", response_model=ItemAddOut)
def add_item(item_id: int, data: ItemAdd, db: DB):
    """«+» como compra de hoy (ver shopping.add_purchase). Sin catálogo."""
    item = _get_or_404(db, item_id)
    lot, added, created, fixed, corrected = shopping.add_purchase(
        db, item, data.quantity, data.correct
    )
    db.commit()
    for i in (lot, fixed):
        if i is not None:
            db.refresh(i)
    return ItemAddOut(item=lot, added=added, created=created, fixed=fixed, corrected=corrected)


@router.post("/{item_id}/move", response_model=ItemRead)
def move_item(item_id: int, data: ItemMove, db: DB):
    """Congelar/descongelar (y su deshacer) o colocar un lote al darlo de alta desde un ticket.
    Sin catalog.remember: el producto conserva su ubicación y vida útil habituales."""
    item = _get_or_404(db, item_id)
    if "frozen_on" in data.model_fields_set:
        item.frozen_on = data.frozen_on
    elif data.location != Location.freezer:
        item.frozen_on = None
    elif item.location != Location.freezer:
        item.frozen_on = today()
    item.location, item.expiry_date = data.location, data.expiry_date
    shopping.sync_item(db, item)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, db: DB):
    item = _get_or_404(db, item_id)
    shopping.delete_item(db, item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
