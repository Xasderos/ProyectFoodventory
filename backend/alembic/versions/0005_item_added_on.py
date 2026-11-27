"""item added_on (fecha de compra del lote)

Los Items existentes toman la fecha de su created_at.

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.add_column(sa.Column('added_on', sa.Date(), nullable=True))
    op.execute("UPDATE items SET added_on = COALESCE(date(created_at), date('now'))")
    with op.batch_alter_table('items') as b:
        b.alter_column('added_on', existing_type=sa.Date(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.drop_column('added_on')
