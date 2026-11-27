"""historial de consumo, catálogo predeterminado (products.builtin) y app_meta

Revision ID: 0008
Revises: 0007
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('products') as b:
        b.add_column(sa.Column('builtin', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        'consumption',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('item_id', sa.Integer(), sa.ForeignKey('items.id', ondelete='SET NULL')),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('unit', sa.Enum('unit', 'g', 'kg', 'ml', 'l', name='unit', native_enum=False,
                                  length=10), nullable=False),
        sa.Column('source', sa.String(20), nullable=False),
        sa.Column('consumed_on', sa.Date(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_consumption_name', 'consumption', ['name'])
    op.create_index('ix_consumption_consumed_on', 'consumption', ['consumed_on'])
    op.create_table(
        'app_meta',
        sa.Column('key', sa.String(60), primary_key=True),
        sa.Column('value', sa.String(200), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('app_meta')
    op.drop_index('ix_consumption_consumed_on', 'consumption')
    op.drop_index('ix_consumption_name', 'consumption')
    op.drop_table('consumption')
    with op.batch_alter_table('products') as b:
        b.drop_column('builtin')
