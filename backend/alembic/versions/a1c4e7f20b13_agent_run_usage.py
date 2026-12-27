"""O1/O3: token, chi phí, model, prompt version và lý do fallback trên agent_runs.

Chỉ THÊM cột nullable — dữ liệu cũ giữ nguyên (null = chưa đo).

Revision ID: a1c4e7f20b13
Revises: 7b3c9d2e1f40
Create Date: 2026-12-23 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'a1c4e7f20b13'
down_revision: str | Sequence[str] | None = '7b3c9d2e1f40'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = [
    sa.Column('model', sa.String(length=128), nullable=True),
    sa.Column('prompt_version', sa.String(length=16), nullable=True),
    sa.Column('llm_calls', sa.Integer(), nullable=True),
    sa.Column('input_tokens', sa.Integer(), nullable=True),
    sa.Column('output_tokens', sa.Integer(), nullable=True),
    sa.Column('usage_estimated', sa.Boolean(), nullable=True),
    sa.Column('cost_usd', sa.Float(), nullable=True),
    sa.Column('fallback_reason', sa.String(length=32), nullable=True),
]


def upgrade() -> None:
    with op.batch_alter_table('agent_runs') as batch:
        for column in _COLUMNS:
            batch.add_column(column)
    op.create_index('ix_agent_runs_fallback_reason', 'agent_runs', ['fallback_reason'])


def downgrade() -> None:
    op.drop_index('ix_agent_runs_fallback_reason', table_name='agent_runs')
    with op.batch_alter_table('agent_runs') as batch:
        for column in reversed(_COLUMNS):
            batch.drop_column(column.name)
