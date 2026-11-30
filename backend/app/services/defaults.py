"""Catálogo predeterminado: productos comunes en España (app/data/catalog_es.txt; los del hogar en
app/content/catalog_home_es.txt) con alias de
ticket/marca y vida útil conservadora. Se siembra UNA vez al arrancar (seed_once, app/seed.py) y
desde Productos se puede volver a cargar (solo añade lo que falta) o quitar (solo los que siguen
sin tocar: `builtin`; editar o dar de alta en el inventario los hace del usuario).

Al cargar nunca se pisa nada del usuario: se salta un producto si su nombre ya existe (sin
mayúsculas/tildes, singular/plural) y se descartan los alias ya usados por otro producto.
"""

import unicodedata
from functools import cache
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Location, Meta, Product, Unit
from app.schemas import ProductCreate
from app.services.catalog import key_of

DATA = Path(__file__).resolve().parent.parent / "data" / "catalog_es.txt"
HOME = Path(__file__).resolve().parent.parent / "content" / "catalog_home_es.txt"
SEED_KEY = "default_catalog"
SEED_HOME_KEY = "default_catalog_home"  # BD sembradas antes de existir los del hogar
LOCATIONS = {
    "N": Location.fridge,
    "C": Location.freezer,
    "A": Location.cupboard,
    "O": Location.other,
    "HC": Location.kitchen,
    "HB": Location.bathroom,
    "HL": Location.cleaning,
    "HT": Location.storage,
}


def parse(text: str, source: str = DATA.name) -> list[ProductCreate]:
    """`## Categoría` y luego `Nombre | cantidad unidad | ubicación | días o - | alias; alias`
    (ubicación N/C/A/O; hogar HC cocina, HB baño, HL limpieza, HT trastero)."""
    out: list[ProductCreate] = []
    category = None
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#") and not line.startswith("##"):
            continue
        if line.startswith("##"):
            category = line[2:].strip()
            continue
        try:
            name, qty, loc, days, *rest = [f.strip() for f in line.split("|")]
            q, unit = qty.split()
            out.append(
                ProductCreate(
                    name=name,
                    quantity=float(q),
                    unit=Unit(unit),
                    location=LOCATIONS[loc],
                    category=category,
                    expiry_days=None if days == "-" else int(days),
                    aliases=[a for a in (rest[0].split(";") if rest else []) if a.strip()],
                )
            )
        except (ValueError, KeyError) as e:
            raise ValueError(f"{source}:{n}: {line!r} ({e})") from e
    return out


@cache
def home_products() -> list[ProductCreate]:
    return parse(HOME.read_text(encoding="utf-8"), HOME.name)


@cache
def products() -> list[ProductCreate]:
    return parse(DATA.read_text(encoding="utf-8")) + home_products()


def _loose(name: str) -> set[str]:
    """Claves laxas (sin tildes, singular/plural) para no duplicar «Platano» con «Plátano»."""
    k = "".join(
        c for c in unicodedata.normalize("NFD", key_of(name)) if unicodedata.category(c) != "Mn"
    )
    out = {k, f"{k}s", f"{k}es"}
    if k.endswith("es"):
        out.add(k[:-2])
    if k.endswith("s"):
        out.add(k[:-1])
    return out


def load(db: Session, only: list[ProductCreate] | None = None) -> list[Product]:
    """Añade los predeterminados que faltan (todos o solo `only`). Devuelve los añadidos (sin
    commit)."""
    taken: set[str] = set()
    for p in db.scalars(select(Product)):
        for n in [p.name, *(p.aliases or [])]:
            taken |= _loose(n)
    added = []
    for d in products() if only is None else only:
        if key_of(d.name) in taken or _loose(d.name) & taken:
            continue
        aliases = [a for a in d.aliases if not _loose(a) & taken]
        for n in [d.name, *aliases]:
            taken |= _loose(n)
        p = Product(**d.model_dump(exclude={"aliases"}), aliases=aliases, key=key_of(d.name))
        p.builtin = True
        db.add(p)
        added.append(p)
    db.flush()
    return added


def remove(db: Session, ids: list[int] | None = None) -> int:
    """Quita los predeterminados sin tocar (todos o solo `ids`). No toca el inventario."""
    stmt = delete(Product).where(Product.builtin.is_(True))
    if ids is not None:
        stmt = stmt.where(Product.id.in_(ids))
    return db.execute(stmt).rowcount


def seed_once(db: Session) -> int | None:
    """Primera vez (BD nueva o recién actualizada): carga el catálogo. Luego nunca más, aunque se
    quite (el usuario decide). Devuelve cuántos ha añadido o None si ya estaba sembrado.
    Una BD sembrada antes de existir los del hogar los recibe una vez (solo esos)."""
    if db.get(Meta, SEED_KEY) is None:
        n = len(load(db))
        db.add(Meta(key=SEED_KEY, value=str(n)))
    elif db.get(Meta, SEED_HOME_KEY) is None:
        n = len(load(db, home_products()))
    else:
        return None
    db.add(Meta(key=SEED_HOME_KEY, value=str(n)))
    db.commit()
    return n
