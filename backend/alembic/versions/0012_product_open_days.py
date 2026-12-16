"""margen de abierto a mano en el catálogo (products.open_days)

Revision ID: 0012
Revises: 0011
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('products') as b:
        b.add_column(sa.Column('open_days', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('products') as b:
        b.drop_column('open_days')
