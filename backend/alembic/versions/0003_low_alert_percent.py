"""low alert as percentage

min_quantity (umbral absoluto) → low_alert (0|25|50|75 % de full_quantity, None = sin aviso).
Datos: full_quantity = quantity; los umbrales existentes se aproximan al % más cercano.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STEPS = (0, 25, 50, 75)


def upgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.add_column(sa.Column('low_alert', sa.Integer(), nullable=True))
        b.add_column(sa.Column('full_quantity', sa.Float(), nullable=False, server_default='0'))
    conn = op.get_bind()
    rows = conn.execute(sa.text('SELECT id, quantity, min_quantity FROM items')).all()
    for id_, qty, min_q in rows:
        if min_q is None or not qty:
            pct = 0
        else:
            pct = min(STEPS, key=lambda s: abs(s - 100 * min_q / qty))
        conn.execute(
            sa.text('UPDATE items SET low_alert = :p, full_quantity = :q WHERE id = :i'),
            {'p': pct, 'q': qty or 0, 'i': id_},
        )
    with op.batch_alter_table('items') as b:
        b.drop_column('min_quantity')


def downgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.add_column(sa.Column('min_quantity', sa.Float(), nullable=True))
    op.execute(
        'UPDATE items SET min_quantity = full_quantity * low_alert / 100.0 '
        'WHERE low_alert IS NOT NULL'
    )
    with op.batch_alter_table('items') as b:
        b.drop_column('full_quantity')
        b.drop_column('low_alert')
