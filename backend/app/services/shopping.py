"""Reglas que conectan inventario y lista de la compra. Toda la lógica "automática" vive aquí.

- Lotes: varios Items con el mismo nombre (sin mayúsculas) son lotes del mismo producto, cada uno
  con su fecha de compra (added_on). El aviso y la lista de la compra van POR PRODUCTO (grupo).
- Un producto está "bajo" si el lote más reciente tiene low_alert y
  Σ quantity de los lotes <= máx(full_quantity) · low_alert %. low_alert = 0 → solo al agotarse.
- full_quantity (100 %) de cada lote nunca es menor que su quantity: sync_item la sube si hace falta.
- sync_item(): llamar tras CUALQUIER cambio de un Item (alta, edición, ajuste, compra).
  · sin entrada pero con una de texto libre con su nombre o alias (p. ej. quedó huérfana al borrar
    el último lote) → se vincula (sigue siendo manual): nunca dos entradas del mismo producto.
  · bajo y sin entrada → crea entrada auto (vinculada al lote más reciente) con cantidad sugerida.
  · ya no bajo y su entrada es auto → la retira (las manuales se respetan).
  · mantiene el nombre de la entrada igual al del producto.
- Histórico: como mucho MAX_EMPTY_LOTS lotes agotados por producto; al pasarse se borran los más
  antiguos (prune_empty_lots, desde sync_item). Los marcados como caducados no se borran solos.
- Caducados: expire_lots() da por agotado (cantidad 0) todo lote con existencias cuya fecha ya pasó
  y guarda lo que tenía en expired_qty (aviso «Caducado» hasta que se resuelve o se repone).
- Abrir (open_lot): en un lote de varias unidades (ud) se abre UNA: se separa en un lote propio
  (mismas fechas/ubicación). Cerrar (close_lot) la vuelve a juntar con su lote gemelo.
- add_purchase(): el + de la tarjeta es una compra (lote de hoy, caducidad de la vida útil), salvo
  que corrija un − de hoy.
- Las funciones no hacen commit: lo hace el router (una transacción por petición).
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import today
from app.models import Item, Product, ShoppingItem, Unit
from app.services import catalog, consumption

# Cantidad mínima sugerida por unidad (coincide con el paso +/- del frontend, labels.ts STEP).
MAX_EMPTY_LOTS = 3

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


def is_expired(item: Item) -> bool:
    return item.expiry_date is not None and item.expiry_date < today()


def prune_empty_lots(db: Session, lots: list[Item], keep: Item, entry: ShoppingItem | None):
    """Deja como mucho MAX_EMPTY_LOTS lotes agotados (histórico). Se borran los más antiguos; nunca
    el lote que se acaba de tocar, el más reciente (al que va la entrada) ni los marcados como
    caducados (su aviso debe verse). Devuelve los lotes que quedan."""
    empty = [i for i in lots if i.quantity <= 0]
    extra = len(empty) - MAX_EMPTY_LOTS
    if extra <= 0:
        return lots
    candidates = [i for i in empty if i is not keep and i is not lots[-1] and i.expired_qty is None]
    candidates.sort(key=lambda i: (i.added_on, i.id))
    gone = candidates[:extra]
    for lot in gone:
        if entry is not None and entry.item_id == lot.id:
            entry.item_id = lots[-1].id
        db.delete(lot)
    if gone:
        db.flush()
    return [i for i in lots if i not in gone]


def sync_item(db: Session, item: Item) -> None:
    if item.full_quantity is None or item.quantity > item.full_quantity:
        item.full_quantity = item.quantity
    # El aviso «Caducado» se va al reponer o al quitar/cambiar la fecha caducada.
    if item.expired_qty is not None and (item.quantity > 0 or not is_expired(item)):
        item.expired_qty = None
    db.flush()  # asegura item.id en altas y que la consulta de lotes vea los cambios
    lots = lots_of(db, item.name)
    entry = entry_for(db, lots) or adopt_orphan(db, item.name, lots[-1])
    lots = prune_empty_lots(db, lots, item, entry)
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


def expire_lots(db: Session) -> int:
    """Lotes con existencias y fecha de caducidad pasada → agotados (expired_qty = lo que tenían).
    Se llama al listar el inventario. Devuelve cuántos ha marcado."""
    stale = db.scalars(select(Item).where(Item.expiry_date < today(), Item.quantity > 0)).all()
    for item in stale:
        item.expired_qty = item.quantity
        item.quantity = 0
        sync_item(db, item)
    return len(stale)


def purchase(
    db: Session, entry: ShoppingItem, qty: float | None
) -> tuple[Item | None, float, bool]:
    """Marca una entrada como comprada: la borra y, si está vinculada (o su nombre coincide con un
    producto en casa), añade `qty` (o la cantidad de la entrada) vía restock. Sin lotes pero en el
    catálogo (por nombre o alias) → lote nuevo con sus datos. Texto libre: solo se borra.
    Devuelve (lote, añadido, lote_nuevo)."""
    item = db.get(Item, entry.item_id) if entry.item_id else find_item_by_name(db, entry.name)
    product = None if item else catalog.find(db, entry.name)
    qty = qty if qty is not None else entry.quantity
    if qty is None and product:
        qty = product.quantity
    db.delete(entry)
    db.flush()
    if item and qty:
        item, created = restock(db, item, qty)
        return item, qty, created
    if item:
        sync_item(db, item)
    elif product and qty:  # sin lotes en casa pero en el catálogo: lote nuevo con sus datos
        return from_catalog(db, product, qty), qty, True
    return item, 0.0, False


def from_catalog(db: Session, product: Product, qty: float) -> Item:
    """Lote nuevo (comprado hoy) de un producto del catálogo que no está en casa."""
    lot = Item(
        name=product.name,
        quantity=round(qty, 3),
        full_quantity=round(qty, 3),
        unit=product.unit,
        location=product.location,
        category=product.category,
        low_alert=product.low_alert,
        expiry_date=today() + timedelta(days=product.expiry_days)
        if product.expiry_days is not None
        else None,
        added_on=today(),
    )
    db.add(lot)
    sync_item(db, lot)
    return lot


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
    item.opened_on = item.frozen_on = None  # repuesto = envase nuevo
    if product and product.expiry_days is not None:
        item.expiry_date = expiry
    sync_item(db, item)
    return item, False


def adopt_orphan(db: Session, name: str, lot: Item) -> ShoppingItem | None:
    """Entrada de texto libre con el nombre del producto o uno de sus alias → se vincula a `lot`."""
    product = catalog.find(db, name)
    names = [name, *(product.aliases or [] if product else [])]
    entry = next((e for n in names if (e := unlinked_entry(db, n))), None)
    if entry is not None:
        entry.item_id = lot.id
        db.flush()
    return entry


def unlinked_entry(db: Session, name: str) -> ShoppingItem | None:
    """Entrada sin vincular con ese nombre (sin mayúsculas): evita duplicar texto libre."""
    key = catalog.key_of(name)
    return next(
        (
            e
            for e in db.scalars(select(ShoppingItem).where(ShoppingItem.item_id.is_(None)))
            if catalog.key_of(e.name) == key
        ),
        None,
    )


def find_item_by_name(db: Session, name: str) -> Item | None:
    """Vincula entradas escritas a mano con el inventario si el nombre coincide (sin mayúsculas):
    el lote más reciente."""
    lots = lots_of(db, name)
    return lots[-1] if lots else None


def _twin_fields(i: Item) -> tuple:
    return (catalog.key_of(i.name), i.unit, i.location, i.added_on, i.expiry_date, i.frozen_on)


def open_lot(db: Session, item: Item, opened_on) -> tuple[list[Item], list[int]]:
    """Abrir (fecha) o cambiar la fecha de apertura. Lote cerrado de >1 ud → se abre solo una
    (lote nuevo de 1 ud); el resto sigue cerrado. Devuelve (lotes cambiados, ids borrados)."""
    if opened_on is None:
        return close_lot(db, item)
    if item.opened_on is None and item.unit == Unit.unit and item.quantity > 1:
        piece = Item(
            name=item.name,
            quantity=1,
            full_quantity=1,
            unit=item.unit,
            location=item.location,
            category=item.category,
            low_alert=item.low_alert,
            expiry_date=item.expiry_date,
            notes=item.notes,
            added_on=item.added_on,
            frozen_on=item.frozen_on,
            opened_on=opened_on,
        )
        item.quantity = round(item.quantity - 1, 3)  # full_quantity igual: el aviso no cambia
        db.add(piece)
        sync_item(db, piece)
        return [piece, item], []
    item.opened_on = opened_on
    return [item], []


def close_lot(db: Session, item: Item) -> tuple[list[Item], list[int]]:
    """Cerrar: si hay un lote gemelo cerrado (misma compra, caducidad, ubicación; en ud) se vuelve a
    juntar con él (deshace la separación de open_lot); si no, solo se quita la fecha."""
    item.opened_on = None
    twin = None
    if item.unit == Unit.unit:
        twin = next(
            (
                lot
                for lot in reversed(lots_of(db, item.name))
                if lot.id != item.id
                and lot.opened_on is None
                and lot.expired_qty is None
                and _twin_fields(lot) == _twin_fields(item)
            ),
            None,
        )
    if twin is None:
        sync_item(db, item)
        return [item], []
    twin.quantity = round(twin.quantity + item.quantity, 3)
    consumption.move_rows(db, item, twin)
    removed = item.id
    delete_item(db, item)
    sync_item(db, twin)
    return [twin], [removed]


def add_purchase(
    db: Session, item: Item, qty: float | None, correct: bool = True
) -> tuple[Item | None, float, bool, Item | None, float]:
    """«+» como compra. Primero corrige un − de hoy (correct): se devuelve a su lote y cuenta
    como no gastado. El resto entra como compra de hoy: al lote ya comprado hoy (con existencias,
    cerrado) o vía restock(item) (lote nuevo / repone el agotado, caducidad = hoy + vida útil).
    Devuelve (lote_compra, añadido, creado, lote_corregido, corregido)."""
    lots = lots_of(db, item.name)
    if qty is None:
        product = catalog.find(db, item.name)
        qty = (product.quantity if product else None) or lots[-1].full_quantity or 1
    fixed, corrected = None, 0.0
    if correct and (row := consumption.last_spent_today(db, lots)):
        fixed = db.get(Item, row.item_id)
        corrected = round(min(qty, row.quantity), 3)
        fixed.quantity = round(fixed.quantity + corrected, 3)
        consumption.track_adjust(db, fixed, corrected)
        sync_item(db, fixed)
        qty = round(qty - corrected, 3)
    if qty <= 0:
        return None, 0.0, False, fixed, corrected
    same_day = next(
        (
            lot
            for lot in reversed(lots)
            if lot.added_on == today()
            and lot.quantity > 0
            and lot.opened_on is None
            and lot.location == item.location
        ),
        None,
    )
    if same_day is not None:
        same_day.quantity = round(same_day.quantity + qty, 3)
        sync_item(db, same_day)
        return same_day, qty, False, fixed, corrected
    lot, created = restock(db, item, qty)
    return lot, qty, created, fixed, corrected
