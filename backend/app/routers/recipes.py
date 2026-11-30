"""Recetas: /api/recipes. Lista, favorita y recetas propias (alta, edición, borrado).

Editar una predeterminada la hace propia (builtin=False) y conserva su `key` original: la
sincronía del arranque ya no la toca ni la vuelve a crear. Borrar una propia la elimina (si era una
predeterminada editada, la original vuelve en el siguiente arranque); borrar una predeterminada la
oculta (`hidden`), porque la sincronía la recrearía. GET devuelve también las ocultas (el cliente
las filtra y ofrece restaurarlas).
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Recipe
from app.schemas import RecipeInput, RecipeRead, RecipeUpdate
from app.services.catalog import key_of

router = APIRouter(prefix="/api/recipes", tags=["recipes"])
DB = Annotated[Session, Depends(get_db)]


def _get(db: Session, recipe_id: int) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Receta no encontrada")
    return recipe


def _check_name(db: Session, name: str, skip: int | None = None) -> None:
    key = key_of(name)
    for r in db.scalars(select(Recipe).where(Recipe.id != (skip or 0))):
        if key in (r.key, key_of(r.name)):
            msg = "Ya hay una receta con ese nombre"
            if r.hidden:
                msg += " (una predeterminada borrada: restáurala o usa otro nombre)"
            raise HTTPException(status.HTTP_409_CONFLICT, msg)


def _apply(recipe: Recipe, data: RecipeInput) -> None:
    recipe.name = data.name
    recipe.servings = data.servings
    recipe.minutes = data.minutes
    recipe.category = data.category
    recipe.ingredients = [i.model_dump(mode="json") for i in data.ingredients]
    recipe.steps = data.steps


@router.get("", response_model=list[RecipeRead])
def list_recipes(db: DB):
    return db.scalars(select(Recipe).order_by(Recipe.name)).all()


@router.post("", response_model=RecipeRead, status_code=status.HTTP_201_CREATED)
def create_recipe(data: RecipeInput, db: DB):
    _check_name(db, data.name)
    recipe = Recipe(key=key_of(data.name), builtin=False, favorite=data.favorite)
    _apply(recipe, data)
    db.add(recipe)
    db.commit()
    db.refresh(recipe)
    return recipe


@router.put("/{recipe_id}", response_model=RecipeRead)
def replace_recipe(recipe_id: int, data: RecipeInput, db: DB):
    recipe = _get(db, recipe_id)
    _check_name(db, data.name, skip=recipe.id)
    if not recipe.builtin:  # una predeterminada editada conserva su key (no reaparece)
        recipe.key = key_of(data.name)
    recipe.builtin = False
    recipe.hidden = False
    _apply(recipe, data)
    db.commit()
    db.refresh(recipe)
    return recipe


@router.patch("/{recipe_id}", response_model=RecipeRead)
def update_recipe(recipe_id: int, data: RecipeUpdate, db: DB):
    recipe = _get(db, recipe_id)
    recipe.favorite = data.favorite
    db.commit()
    db.refresh(recipe)
    return recipe


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: int, db: DB):
    recipe = _get(db, recipe_id)
    if recipe.builtin:
        recipe.hidden = True
    else:
        db.delete(recipe)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/restore", response_model=list[RecipeRead])
def restore_recipes(db: DB, ids: Annotated[list[int] | None, Body(embed=True)] = None):
    """Vuelve a mostrar predeterminadas borradas: las de `ids` (Deshacer) o todas. Devuelve las
    restauradas."""
    query = select(Recipe).where(Recipe.hidden.is_(True))
    if ids is not None:
        query = query.where(Recipe.id.in_(ids))
    restored = list(db.scalars(query))
    for r in restored:
        r.hidden = False
    db.commit()
    return restored
