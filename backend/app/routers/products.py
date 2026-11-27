"""Catálogo de productos: /api/products. Se rellena solo desde el inventario; aquí se edita."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Product
from app.schemas import (
    DefaultsLoaded,
    DefaultsRemove,
    DefaultsRemoved,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    clean_aliases,
)
from app.services import catalog, defaults

router = APIRouter(prefix="/api/products", tags=["products"])
DB = Annotated[Session, Depends(get_db)]


def _get_or_404(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Producto no encontrado")
    return product


def _check_unique(db: Session, names: list[str], exclude_id: int | None = None) -> None:
    """Nombre y alias no pueden estar ya usados por otro producto (como nombre o alias)."""
    other = catalog.conflict(db, names, exclude_id)
    if other is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ya existe «{other.name}» en el catálogo")


@router.get("", response_model=list[ProductRead])
def list_products(db: DB):
    return db.scalars(select(Product).order_by(func.lower(Product.name))).all()


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate, db: DB):
    _check_unique(db, [data.name, *data.aliases])
    product = Product(**data.model_dump(), key=catalog.key_of(data.name))
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.post("/defaults", response_model=DefaultsLoaded)
def load_defaults(db: DB):
    """Carga el catálogo predeterminado (solo lo que falta; nunca pisa productos del usuario)."""
    ids = [p.id for p in defaults.load(db)]
    db.commit()
    return DefaultsLoaded(ids=ids)


@router.post("/defaults/remove", response_model=DefaultsRemoved)
def remove_defaults(data: DefaultsRemove, db: DB):
    """Quita los predeterminados sin tocar (todos, o los `ids` de una carga para deshacerla)."""
    n = defaults.remove(db, data.ids)
    db.commit()
    return DefaultsRemoved(removed=n)


@router.patch("/{product_id}", response_model=ProductRead)
def update_product(product_id: int, data: ProductUpdate, db: DB):
    product = _get_or_404(db, product_id)
    changes = data.model_dump(exclude_unset=True)
    name = changes.get("name", product.name)
    changes["aliases"] = clean_aliases(changes.get("aliases", product.aliases), name)
    _check_unique(db, [name, *changes["aliases"]], exclude_id=product.id)
    product.builtin = False  # editado a mano: ya no es un predeterminado sin tocar
    if "name" in changes:
        product.key = catalog.key_of(name)
    for k, v in changes.items():
        setattr(product, k, v)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: DB):
    db.delete(_get_or_404(db, product_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
