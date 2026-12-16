"""compras sugeridas descartadas (suggestion_dismissals)

Revision ID: 0013
Revises: 0012
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'suggestion_dismissals',
        sa.Column('key', sa.String(length=120), primary_key=True),
        sa.Column('until', sa.Date(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('suggestion_dismissals')
