"""Stage 4 P4.2: impact observations and explainable priority assessments.

Additive only; no existing table or row is modified.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012_priorities"
down_revision = "0011_insights"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "impact_observations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column(
            "feedback_id",
            sa.BigInteger(),
            sa.ForeignKey("feedback_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "analysis_id",
            sa.BigInteger(),
            sa.ForeignKey("feedback_analyses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("issue_number", sa.Integer(), nullable=False),
        sa.Column("feedback_type", sa.String(length=40), nullable=False),
        sa.Column("module", sa.String(length=60), nullable=False),
        sa.Column("severity_signal", sa.String(length=20), nullable=False),
        sa.Column("scope_signal", sa.String(length=30), nullable=False),
        sa.Column("workaround", sa.String(length=20), nullable=False, server_default="unstated"),
        sa.Column("recurrence", sa.String(length=20), nullable=False, server_default="single_issue"),
        sa.Column("evidence_quote", sa.Text(), nullable=True),
        sa.Column("signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("missing_dimensions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_unique_constraint(
        "uq_impact_observation_analysis", "impact_observations", ["analysis_id"]
    )
    op.create_index(
        "ix_impact_observation_issue", "impact_observations", ["issue_number"]
    )

    op.create_table(
        "priority_assessments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("issue_number", sa.Integer(), nullable=False),
        sa.Column(
            "feedback_id",
            sa.BigInteger(),
            sa.ForeignKey("feedback_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "analysis_id",
            sa.BigInteger(),
            sa.ForeignKey("feedback_analyses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("priority_level", sa.String(length=4), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("dimensions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("rationale", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("missing_dimensions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("method_version", sa.String(length=40), nullable=False, server_default="p4.2-v1"),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_unique_constraint(
        "uq_priority_assessment_issue", "priority_assessments", ["issue_number"]
    )
    op.create_index(
        "ix_priority_assessment_tier", "priority_assessments", ["priority_level"]
    )


def downgrade() -> None:
    op.drop_index("ix_priority_assessment_tier", table_name="priority_assessments")
    op.drop_constraint(
        "uq_priority_assessment_issue", "priority_assessments", type_="unique"
    )
    op.drop_table("priority_assessments")
    op.drop_index("ix_impact_observation_issue", table_name="impact_observations")
    op.drop_constraint(
        "uq_impact_observation_analysis", "impact_observations", type_="unique"
    )
    op.drop_table("impact_observations")
