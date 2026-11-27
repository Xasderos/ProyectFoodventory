"""Catálogo de productos (Product): guarda la versión más reciente de cada producto por nombre.

- remember(): llamar tras el alta o la edición (diálogo) de un Item. Los +/− y las compras NO
  cuentan: solo cambian existencias, no el "modelo" del producto.
- La cantidad habitual es full_quantity (lo que se añadió / el último 100 % fijado a mano).
- La vida útil se guarda en días (expiry_date − fecha de compra del lote, added_on). Un lote sin
  fecha NO la borra (quitar la fecha de un lote no es olvidar el producto): solo se olvida desde la
  vista Productos (PATCH /api/products).
- Alias: otros nombres del mismo producto (cómo sale en el ticket…). find() los reconoce y
  canonical() traduce un alias al nombre del producto: así un alta o una compra con el alias cae en
  los mismos lotes. Un alias no puede ser el nombre ni el alias de otro producto (conflict()).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import today
from app.models import Item, Product


def key_of(name: str) -> str:
    return name.strip().casefold()


def find(db: Session, name: str) -> Product | None:
    """Producto por nombre o, si no, por alias (sin mayúsculas)."""
    key = key_of(name)
    product = db.scalar(select(Product).where(Product.key == key))
    if product is None:  # pocos productos: alias filtrados en Python (casefold con tildes)
        product = next(
            (p for p in db.scalars(select(Product)) if key in {key_of(a) for a in p.aliases or []}),
            None,
        )
    return product


def canonical(db: Session, name: str) -> str:
    """Nombre del producto si `name` es uno de sus alias; si no, `name` tal cual."""
    product = find(db, name)
    return product.name if product and product.key != key_of(name) else name


def conflict(db: Session, names: list[str], exclude_id: int | None = None) -> Product | None:
    """Otro producto que ya usa alguno de esos nombres (como nombre o alias)."""
    for n in names:
        other = find(db, n)
        if other is not None and other.id != exclude_id:
            return other
    return None


def expiry_days(item: Item) -> int | None:
    if item.expiry_date is None:
        return None
    days = (item.expiry_date - (item.added_on or today())).days
    return days if days >= 0 else None


def remember(db: Session, item: Item) -> Product:
    db.flush()  # added_on disponible en altas
    product = find(db, item.name)
    if product is None:
        product = Product(key=key_of(item.name), aliases=[])
        db.add(product)
    if product.key == key_of(item.name):  # por alias no se renombra el producto
        product.name = item.name
    product.builtin = False  # ya es "tuyo": no se quita con los predeterminados
    product.quantity = item.full_quantity or item.quantity
    product.unit = item.unit
    product.location = item.location
    product.category = item.category
    product.low_alert = item.low_alert
    days = expiry_days(item)
    if days is not None:
        product.expiry_days = days
    return product
