"""add token usage and finish_reason to feedback_analyses

Revision ID: 0005_analysis_usage
Revises: 0004_ai_provider_configs
Create Date: 2026-12-04

Records real-model token consumption and finish_reason so truncated or
filtered outputs can be audited instead of being silently stored.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_analysis_usage"
down_revision = "0004_ai_provider_configs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("feedback_analyses", sa.Column("prompt_tokens", sa.Integer(), nullable=True))
    op.add_column("feedback_analyses", sa.Column("completion_tokens", sa.Integer(), nullable=True))
    op.add_column("feedback_analyses", sa.Column("total_tokens", sa.Integer(), nullable=True))
    op.add_column("feedback_analyses", sa.Column("finish_reason", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("feedback_analyses", "finish_reason")
    op.drop_column("feedback_analyses", "total_tokens")
    op.drop_column("feedback_analyses", "completion_tokens")
    op.drop_column("feedback_analyses", "prompt_tokens")
