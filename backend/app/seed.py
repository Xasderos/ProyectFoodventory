"""`python -m app.seed`: siembra el catálogo predeterminado la primera vez (tras las migraciones)."""

import logging

from app.db import SessionLocal
from app.services import defaults

if __name__ == "__main__":
    with SessionLocal() as db:
        n = defaults.seed_once(db)
    if n is not None:
        logging.basicConfig(level=logging.INFO)
        logging.info("Catálogo predeterminado: %d productos añadidos", n)
