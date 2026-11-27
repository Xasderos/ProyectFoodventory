"""item expired_qty (lote dado por agotado al caducar)

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.add_column(sa.Column('expired_qty', sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.drop_column('expired_qty')
