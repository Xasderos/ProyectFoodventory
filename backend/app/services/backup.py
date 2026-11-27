"""Backups automáticos de la BD SQLite: copia consistente en caliente + rotación.

Las copias van a `<carpeta de la BD>/backups/` (en Docker: ./data/backups del host).
`python -m app.services.backup` fuerza una copia ahora (lo usa `make backup`).
"""

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from app.config import settings

log = logging.getLogger("uvicorn.error")
PREFIX = "foodventory-"
CHECK_EVERY = 3600  # s entre comprobaciones de si toca copia


def db_path() -> Path | None:
    """Ruta del fichero SQLite, o None si la BD no es un fichero (memoria, otro motor)."""
    url = settings.database_url
    if not url.startswith("sqlite:///") or ":memory:" in url:
        return None
    return Path(url.removeprefix("sqlite:///"))


def backup_dir(db: Path) -> Path:
    return db.parent / "backups"


def existing(folder: Path) -> list[Path]:
    """Copias existentes, de la más antigua a la más reciente (el nombre ordena por fecha)."""
    return sorted(folder.glob(f"{PREFIX}*.db"))


def make_backup(db: Path, now: datetime | None = None) -> Path:
    """Copia consistente con la API de backup de SQLite (válida con la app escribiendo)."""
    folder = backup_dir(db)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y-%m-%d_%H%M%S")
    target = folder / f"{PREFIX}{stamp}.db"
    tmp = target.with_suffix(".tmp")
    src, dst = sqlite3.connect(db), sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    tmp.replace(target)  # atómico: nunca queda una copia a medias con nombre válido
    return target


def prune(folder: Path, keep: int) -> list[Path]:
    """Borra las copias más antiguas dejando las `keep` más recientes."""
    old = existing(folder)[:-keep] if keep > 0 else []
    for f in old:
        f.unlink(missing_ok=True)
    return old


def due(folder: Path, every_hours: int, now: datetime | None = None) -> bool:
    """Toca copia si no hay ninguna o la última es más antigua que el intervalo."""
    files = existing(folder)
    if not files:
        return True
    last = datetime.fromtimestamp(files[-1].stat().st_mtime)
    return (now or datetime.now()) - last >= timedelta(hours=every_hours)


def run_once() -> Path | None:
    """Hace copia si toca y rota. Devuelve la copia nueva o None."""
    db = db_path()
    if db is None or not db.exists() or settings.backup_keep <= 0:
        return None
    folder = backup_dir(db)
    if not due(folder, settings.backup_hours):
        return None
    new = make_backup(db)
    prune(folder, settings.backup_keep)
    log.info("Backup creado: %s", new.name)
    return new


async def loop() -> None:
    """Tarea de fondo de la app: comprueba cada hora (1 worker ⇒ sin duplicados)."""
    while True:
        try:
            await asyncio.to_thread(run_once)
        except Exception:
            log.exception("Fallo en el backup automático")
        await asyncio.sleep(CHECK_EVERY)


def enabled() -> bool:
    return db_path() is not None and settings.backup_keep > 0


if __name__ == "__main__":
    db = db_path()
    if db is None or not db.exists():
        raise SystemExit("No hay BD SQLite en fichero que copiar.")
    print(make_backup(db))
    if settings.backup_keep > 0:
        prune(backup_dir(db), settings.backup_keep)
