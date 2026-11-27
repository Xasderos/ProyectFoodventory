"""Backups: copia consistente, rotación y cuándo toca."""

import os
import sqlite3
from datetime import datetime, timedelta

from app.services import backup


def _db(tmp_path):
    db = tmp_path / "foodventory.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE t (x)")
    con.execute("INSERT INTO t VALUES (42)")
    con.commit()
    con.close()
    return db


def test_make_backup_copies_data(tmp_path):
    db = _db(tmp_path)
    out = backup.make_backup(db)
    assert out.parent == tmp_path / "backups"
    assert sqlite3.connect(out).execute("SELECT x FROM t").fetchone() == (42,)
    assert not list(out.parent.glob("*.tmp"))


def test_prune_keeps_newest(tmp_path):
    db = _db(tmp_path)
    t0 = datetime(2026, 1, 1)
    made = [backup.make_backup(db, t0 + timedelta(days=i)) for i in range(5)]
    removed = backup.prune(tmp_path / "backups", keep=2)
    assert removed == made[:3]
    assert backup.existing(tmp_path / "backups") == made[3:]


def test_due(tmp_path):
    folder = tmp_path / "backups"
    assert backup.due(folder, 24)  # sin copias
    out = backup.make_backup(_db(tmp_path))
    assert not backup.due(folder, 24)
    old = (datetime.now() - timedelta(hours=25)).timestamp()
    os.utime(out, (old, old))
    assert backup.due(folder, 24)


def test_disabled_for_memory_db():
    assert backup.db_path() is None  # los tests usan sqlite en memoria
    assert backup.run_once() is None
