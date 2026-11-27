"""Recetas: /api/recipes. Lista (con ingredientes) y marcar favorita."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Recipe
from app.schemas import RecipeRead, RecipeUpdate

router = APIRouter(prefix="/api/recipes", tags=["recipes"])
DB = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[RecipeRead])
def list_recipes(db: DB):
    return db.scalars(select(Recipe).order_by(Recipe.name)).all()


@router.patch("/{recipe_id}", response_model=RecipeRead)
def update_recipe(recipe_id: int, data: RecipeUpdate, db: DB):
    recipe = db.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Receta no encontrada")
    recipe.favorite = data.favorite
    db.commit()
    db.refresh(recipe)
    return recipe
