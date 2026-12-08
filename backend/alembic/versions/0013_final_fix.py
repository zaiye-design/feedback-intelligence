"""final fix: priority score ranges + insight snapshot history

Revision ID: 0013_final_fix
Revises: 0012_priorities
Create Date: 2026-12-07
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0013_final_fix"
down_revision = "0012_priorities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("insight_runs_method_version_key", "insight_runs", type_="unique")
    op.add_column(
        "insight_runs",
        sa.Column("superseded_by_run_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_insight_runs_superseded_by",
        "insight_runs",
        "insight_runs",
        ["superseded_by_run_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "priority_assessments",
        sa.Column("priority_level_high", sa.String(length=4), nullable=False, server_default="P3"),
    )
    op.add_column(
        "priority_assessments",
        sa.Column("priority_tentative", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "priority_assessments",
        sa.Column("score_low", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "priority_assessments",
        sa.Column("score_high", sa.Float(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("priority_assessments", "score_high")
    op.drop_column("priority_assessments", "score_low")
    op.drop_column("priority_assessments", "priority_tentative")
    op.drop_column("priority_assessments", "priority_level_high")

    op.drop_constraint("fk_insight_runs_superseded_by", "insight_runs", type_="foreignkey")
    op.drop_column("insight_runs", "superseded_by_run_id")
    op.create_unique_constraint(
        "insight_runs_method_version_key", "insight_runs", ["method_version"]
    )
