"""Reglas que conectan inventario y lista de la compra. Toda la lógica "automática" vive aquí.

- Lotes: varios Items con el mismo nombre (sin mayúsculas) son lotes del mismo producto, cada uno
  con su fecha de compra (added_on). El aviso y la lista de la compra van POR PRODUCTO (grupo).
- Un producto está "bajo" si el lote más reciente tiene low_alert y
  Σ quantity de los lotes <= máx(full_quantity) · low_alert %. low_alert = 0 → solo al agotarse.
- full_quantity (100 %) de cada lote nunca es menor que su quantity: sync_item la sube si hace falta.
- sync_item(): llamar tras CUALQUIER cambio de un Item (alta, edición, ajuste, compra).
  · bajo y sin entrada → crea entrada auto (vinculada al lote más reciente) con cantidad sugerida.
  · ya no bajo y su entrada es auto → la retira (las manuales se respetan).
  · mantiene el nombre de la entrada igual al del producto.
- Las funciones no hacen commit: lo hace el router (una transacción por petición).
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import today
from app.models import Item, ShoppingItem, Unit
from app.services import catalog

# Cantidad mínima sugerida por unidad (coincide con el paso +/- del frontend, labels.ts STEP).
MIN_SUGGESTION: dict[Unit, float] = {
    Unit.unit: 1,
    Unit.g: 100,
    Unit.ml: 100,
    Unit.kg: 0.5,
    Unit.l: 0.5,
}


def lots_of(db: Session, name: str) -> list[Item]:
    """Lotes del producto, del más antiguo al más reciente. Filtra en Python: casefold correcto
    con tildes/ñ (lower() de SQLite solo entiende ASCII); un hogar tiene pocos cientos de Items."""
    key = catalog.key_of(name)
    return [i for i in db.scalars(select(Item).order_by(Item.id)) if catalog.key_of(i.name) == key]


def is_low(lots: list[Item]) -> bool:
    if not lots or lots[-1].low_alert is None:
        return False
    full = max(i.full_quantity or 0 for i in lots)
    total = sum(i.quantity for i in lots)
    return round(total, 3) <= round(full * lots[-1].low_alert / 100, 3)


def suggested_quantity(lots: list[Item]) -> float:
    """Lo necesario para volver al stock completo (mínimo un paso)."""
    need = max(i.full_quantity or 0 for i in lots) - sum(i.quantity for i in lots)
    return round(max(need, MIN_SUGGESTION[lots[-1].unit]), 3)


def entry_for(db: Session, lots: list[Item]) -> ShoppingItem | None:
    ids = [i.id for i in lots]
    return db.scalar(select(ShoppingItem).where(ShoppingItem.item_id.in_(ids)).limit(1))


def sync_item(db: Session, item: Item) -> None:
    if item.full_quantity is None or item.quantity > item.full_quantity:
        item.full_quantity = item.quantity
    db.flush()  # asegura item.id en altas y que la consulta de lotes vea los cambios
    lots = lots_of(db, item.name)
    entry = entry_for(db, lots)
    low = is_low(lots)
    if entry is None:
        if low:
            db.add(
                ShoppingItem(
                    name=item.name,
                    item_id=lots[-1].id,
                    quantity=suggested_quantity(lots),
                    auto=True,
                )
            )
        return
    if entry.auto and not low:
        db.delete(entry)
    else:
        entry.name = item.name


def delete_item(db: Session, item: Item) -> None:
    """Borra un lote. Si quedan otros lotes, su entrada pasa al más reciente y se reevalúa el aviso
    (borrar el único lote con existencias puede dejar el producto "bajo"). Si era el último: las
    entradas auto se van con él; las manuales quedan como texto libre."""
    others = [i for i in lots_of(db, item.name) if i.id != item.id]
    entry = entry_for(db, [item])
    if entry is not None:
        if others:
            entry.item_id = others[-1].id
        elif entry.auto:
            db.delete(entry)
        else:
            entry.item_id = None
    db.delete(item)
    db.flush()
    if others:
        sync_item(db, others[-1])


def restock(db: Session, item: Item, qty: float) -> tuple[Item, bool]:
    """Compra de `qty` de un producto. Si el lote vinculado aún tiene existencias → lote NUEVO con la
    fecha de hoy (así se distingue el viejo del nuevo); si está agotado → se repone ese mismo lote,
    que pasa a tener fecha de hoy. La caducidad se recalcula con la vida útil del catálogo.
    Devuelve (lote, creado)."""
    product = catalog.find(db, item.name)
    expiry = (
        today() + timedelta(days=product.expiry_days)
        if product and product.expiry_days is not None
        else None
    )
    if item.quantity > 0:
        lot = Item(
            name=item.name,
            quantity=qty,
            full_quantity=qty,
            unit=item.unit,
            location=item.location,
            category=item.category,
            low_alert=item.low_alert,
            expiry_date=expiry,
            added_on=today(),
        )
        db.add(lot)
        sync_item(db, lot)
        return lot, True
    item.quantity = round(qty, 3)
    item.added_on = today()
    if product and product.expiry_days is not None:
        item.expiry_date = expiry
    sync_item(db, item)
    return item, False


def find_item_by_name(db: Session, name: str) -> Item | None:
    """Vincula entradas escritas a mano con el inventario si el nombre coincide (sin mayúsculas):
    el lote más reciente."""
    lots = lots_of(db, name)
    return lots[-1] if lots else None
