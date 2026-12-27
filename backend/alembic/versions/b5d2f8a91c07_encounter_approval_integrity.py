"""H1: toàn vẹn phê duyệt (approval_hash) và số đo automation bias trên encounters.

Chỉ THÊM cột nullable — encounter cũ có approval_hash = null (integrity "none").

Revision ID: b5d2f8a91c07
Revises: a1c4e7f20b13
Create Date: 2026-12-24 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'b5d2f8a91c07'
down_revision: str | Sequence[str] | None = 'a1c4e7f20b13'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = [
    sa.Column('approval_hash', sa.String(length=64), nullable=True),
    sa.Column('brief_shown_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('review_seconds', sa.Float(), nullable=True),
    sa.Column('plan_edited', sa.Boolean(), nullable=True),
]


def upgrade() -> None:
    with op.batch_alter_table('encounters') as batch:
        for column in _COLUMNS:
            batch.add_column(column)


def downgrade() -> None:
    with op.batch_alter_table('encounters') as batch:
        for column in reversed(_COLUMNS):
            batch.drop_column(column.name)
