"""`python -m app.seed` (tras las migraciones): siembra el catálogo predeterminado la primera vez y
sincroniza las recetas predeterminadas en cada arranque."""

import logging

from app.db import SessionLocal
from app.services import defaults, recipes

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as db:
        n = defaults.seed_once(db)
        r = recipes.sync_builtin(db)
        db.commit()
    if n is not None:
        logging.info("Catálogo predeterminado: %d productos añadidos", n)
    logging.info("Recetas predeterminadas: %d", r)
