"""Reglas que conectan inventario y lista de la compra. Toda la lógica "automática" vive aquí.

- Un producto está "bajo" si tiene low_alert y quantity <= full_quantity · low_alert %.
  low_alert = 0 → solo al agotarse (quantity 0).
- full_quantity (100 %) nunca es menor que quantity: sync_item la sube si hace falta.
- sync_item(): llamar tras CUALQUIER cambio de un Item (alta, edición, ajuste, compra).
  · bajo y sin entrada → crea entrada auto con cantidad sugerida.
  · ya no bajo y su entrada es auto → la retira (las manuales se respetan).
  · mantiene el nombre de la entrada igual al del producto.
- Las funciones no hacen commit: lo hace el router (una transacción por petición).
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Item, ShoppingItem, Unit

# Cantidad mínima sugerida por unidad (coincide con el paso +/- del frontend, labels.ts STEP).
MIN_SUGGESTION: dict[Unit, float] = {
    Unit.unit: 1,
    Unit.g: 100,
    Unit.ml: 100,
    Unit.kg: 0.5,
    Unit.l: 0.5,
}


def is_low(item: Item) -> bool:
    if item.low_alert is None:
        return False
    return item.quantity <= round(item.full_quantity * item.low_alert / 100, 3)


def suggested_quantity(item: Item) -> float:
    """Lo necesario para volver al stock completo (mínimo un paso)."""
    need = item.full_quantity - item.quantity
    return round(max(need, MIN_SUGGESTION[item.unit]), 3)


def entry_for(db: Session, item_id: int) -> ShoppingItem | None:
    return db.scalar(select(ShoppingItem).where(ShoppingItem.item_id == item_id))


def sync_item(db: Session, item: Item) -> None:
    if item.full_quantity is None or item.quantity > item.full_quantity:
        item.full_quantity = item.quantity
    db.flush()  # asegura item.id en altas
    entry = entry_for(db, item.id)
    if entry is None:
        if is_low(item):
            db.add(
                ShoppingItem(
                    name=item.name, item_id=item.id, quantity=suggested_quantity(item), auto=True
                )
            )
        return
    if entry.auto and not is_low(item):
        db.delete(entry)
    else:
        entry.name = item.name


def on_item_deleted(db: Session, item_id: int) -> None:
    """Las entradas auto se van con el producto; las manuales quedan como texto libre."""
    entry = entry_for(db, item_id)
    if entry is None:
        return
    if entry.auto:
        db.delete(entry)
    else:
        entry.item_id = None


def find_item_by_name(db: Session, name: str) -> Item | None:
    """Vincula entradas escritas a mano con el inventario si el nombre coincide (sin mayúsculas)."""
    return db.scalar(select(Item).where(func.lower(Item.name) == name.lower()).limit(1))
