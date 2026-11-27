"""Catálogo de productos (Product): guarda la versión más reciente de cada producto por nombre.

- remember(): llamar tras el alta o la edición (diálogo) de un Item. Los +/− y las compras NO
  cuentan: solo cambian existencias, no el "modelo" del producto.
- La cantidad habitual es full_quantity (lo que se añadió / el último 100 % fijado a mano).
- La vida útil se guarda en días (expiry_date − fecha de compra del lote, added_on). Un lote sin
  fecha NO la borra (quitar la fecha de un lote no es olvidar el producto): solo se olvida desde la
  vista Productos (PATCH /api/products).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import today
from app.models import Item, Product


def key_of(name: str) -> str:
    return name.strip().casefold()


def find(db: Session, name: str) -> Product | None:
    return db.scalar(select(Product).where(Product.key == key_of(name)))


def expiry_days(item: Item) -> int | None:
    if item.expiry_date is None:
        return None
    days = (item.expiry_date - (item.added_on or today())).days
    return days if days >= 0 else None


def remember(db: Session, item: Item) -> Product:
    db.flush()  # added_on disponible en altas
    product = find(db, item.name)
    if product is None:
        product = Product(key=key_of(item.name))
        db.add(product)
    product.name = item.name
    product.quantity = item.full_quantity or item.quantity
    product.unit = item.unit
    product.location = item.location
    product.category = item.category
    product.low_alert = item.low_alert
    days = expiry_days(item)
    if days is not None:
        product.expiry_days = days
    return product
