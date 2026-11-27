"""Recetas predeterminadas (app/content/recipes_es.txt). sync_builtin() se llama al arrancar
(app/seed.py): añade las nuevas, actualiza las existentes y borra las retiradas del fichero,
conservando siempre `favorite` (una favorita retirada se queda). La disponibilidad de
ingredientes se calcula en el cliente (lib/recipes.svelte.ts) con inventario y catálogo.

Formato: `## Nombre | raciones | minutos | categoría`, luego un ingrediente por línea
`Nombre / Alternativa | cantidad unidad` (sin cantidad o `?` = básico «al gusto») y pasos `> …`.
"""

from functools import cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Recipe, Unit
from app.schemas import RecipeIngredient
from app.services.catalog import key_of

DATA = Path(__file__).resolve().parent.parent / "content" / "recipes_es.txt"


def parse(text: str) -> list[dict]:
    out: list[dict] = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") and not line.startswith("##"):
            continue
        try:
            if line.startswith("##"):
                name, servings, minutes, *cat = [f.strip() for f in line[2:].split("|")]
                out.append(
                    {
                        "name": name,
                        "servings": int(servings),
                        "minutes": int(minutes) if minutes not in ("", "-") else None,
                        "category": cat[0] if cat and cat[0] else None,
                        "ingredients": [],
                        "steps": [],
                    }
                )
            elif line.startswith(">"):
                out[-1]["steps"].append(line[1:].strip())
            else:
                names, _, qty = (f.strip() for f in line.partition("|"))
                first, *alts = [x.strip() for x in names.split("/") if x.strip()]
                ing = RecipeIngredient(name=first, alts=alts)
                if qty and qty != "?":
                    q, unit = qty.split()
                    ing.quantity, ing.unit = float(q.replace(",", ".")), Unit(unit)
                out[-1]["ingredients"].append(ing.model_dump(mode="json"))
        except (ValueError, IndexError) as e:
            raise ValueError(f"{DATA.name}:{n}: {raw!r} ({e})") from e
    return out


@cache
def builtin() -> list[dict]:
    return parse(DATA.read_text(encoding="utf-8"))


def sync_builtin(db: Session) -> int:
    """Deja las recetas predeterminadas como en el fichero. Devuelve cuántas hay. Sin commit."""
    current = {r.key: r for r in db.scalars(select(Recipe).where(Recipe.builtin.is_(True)))}
    for data in builtin():
        key = key_of(data["name"])
        recipe = current.pop(key, None) or db.scalar(select(Recipe).where(Recipe.key == key))
        if recipe is None:
            recipe = Recipe(key=key, builtin=True)
            db.add(recipe)
        if recipe.builtin:  # nunca pisa una receta del usuario con el mismo nombre
            for k, v in data.items():
                setattr(recipe, k, v)
    for gone in current.values():
        if not gone.favorite:
            db.delete(gone)
    db.flush()
    return len(builtin())
