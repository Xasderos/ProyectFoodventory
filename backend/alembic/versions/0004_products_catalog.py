"""products catalog

Catálogo persistente de productos. Se rellena con los productos actuales del inventario
(si hay nombres repetidos, gana el editado más recientemente).

Revision ID: 0004
Revises: 0003
"""
from datetime import date, datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _date(v):
    if v is None or isinstance(v, date):
        return v
    return datetime.fromisoformat(str(v)).date()


def upgrade() -> None:
    op.create_table(
        'products',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('key', sa.String(length=120), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('unit', sa.Enum('unit', 'g', 'kg', 'ml', 'l', name='unit', native_enum=False, length=10), nullable=False),
        sa.Column('location', sa.Enum('fridge', 'freezer', 'cupboard', 'other', name='location', native_enum=False, length=20), nullable=False),
        sa.Column('category', sa.String(length=60), nullable=True),
        sa.Column('low_alert', sa.Integer(), nullable=True),
        sa.Column('expiry_days', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key'),
    )
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        'SELECT name, quantity, full_quantity, unit, location, category, low_alert, '
        'expiry_date, created_at, updated_at FROM items ORDER BY updated_at'
    )).all()
    latest = {}
    for r in rows:  # orden ascendente: el último por clave es el más reciente
        latest[r.name.strip().casefold()] = r
    for key, r in latest.items():
        exp, created = _date(r.expiry_date), _date(r.created_at)
        days = (exp - created).days if exp and created else None
        conn.execute(
            sa.text(
                'INSERT INTO products (name, key, quantity, unit, location, category, low_alert, '
                'expiry_days, updated_at) VALUES (:n, :k, :q, :u, :l, :c, :a, :d, :t)'
            ),
            {'n': r.name, 'k': key, 'q': r.full_quantity or r.quantity, 'u': r.unit,
             'l': r.location, 'c': r.category, 'a': r.low_alert,
             'd': days if days is not None and days >= 0 else None, 't': r.updated_at},
        )


def downgrade() -> None:
    op.drop_table('products')
