"""lotes congelados (items.frozen_on)

Revision ID: 0010
Revises: 0009
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.add_column(sa.Column('frozen_on', sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('items') as b:
        b.drop_column('frozen_on')
