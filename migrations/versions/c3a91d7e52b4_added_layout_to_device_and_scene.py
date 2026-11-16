"""Added layout to device and scene

Revision ID: c3a91d7e52b4
Revises: 6ed74759fd50
Create Date: 2026-11-16 22:40:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c3a91d7e52b4'
down_revision: str | Sequence[str] | None = '6ed74759fd50'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('device', schema=None) as batch_op:
        batch_op.add_column(sa.Column('layout', sa.JSON(), nullable=True))

    with op.batch_alter_table('scene', schema=None) as batch_op:
        batch_op.add_column(sa.Column('layout', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('scene', schema=None) as batch_op:
        batch_op.drop_column('layout')

    with op.batch_alter_table('device', schema=None) as batch_op:
        batch_op.drop_column('layout')
