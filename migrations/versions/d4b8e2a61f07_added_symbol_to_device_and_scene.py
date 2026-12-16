"""Added symbol to device and scene

Revision ID: d4b8e2a61f07
Revises: c3a91d7e52b4
Create Date: 2026-12-13 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd4b8e2a61f07'
down_revision: str | Sequence[str] | None = 'c3a91d7e52b4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('device', schema=None) as batch_op:
        batch_op.add_column(sa.Column('symbol', sa.String(), nullable=True))

    with op.batch_alter_table('scene', schema=None) as batch_op:
        batch_op.add_column(sa.Column('symbol', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('scene', schema=None) as batch_op:
        batch_op.drop_column('symbol')

    with op.batch_alter_table('device', schema=None) as batch_op:
        batch_op.drop_column('symbol')
