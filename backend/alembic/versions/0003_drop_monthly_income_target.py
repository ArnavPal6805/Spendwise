"""drop unused users.monthly_income_target

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 16:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('monthly_income_target')


def downgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('monthly_income_target', sa.Numeric(precision=14, scale=2), nullable=True))
