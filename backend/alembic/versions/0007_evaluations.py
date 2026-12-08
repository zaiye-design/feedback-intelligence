"""Stage 3.9: human evaluation workbench.

Model output, automatic rules and human judgement are three separate sources.
These tables store only the human side; AI analyses stay untouched.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_evaluations"
down_revision = "0006_feedback_nature"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluation_cases",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("feedback_id", sa.BigInteger(), nullable=False),
        sa.Column("issue_number", sa.Integer(), nullable=False),
        sa.Column("sample_group", sa.String(length=32), nullable=False, server_default="single_version"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending_review"),
        sa.Column("is_badcase", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["feedback_id"], ["feedback_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("feedback_id", name="uq_evaluation_cases_feedback"),
    )
    op.create_index("ix_evaluation_cases_status", "evaluation_cases", ["status"])
    op.create_index("ix_evaluation_cases_issue_number", "evaluation_cases", ["issue_number"])

    op.create_table(
        "human_evaluations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_id", sa.BigInteger(), nullable=False),
        sa.Column("reviewer", sa.String(length=64), nullable=False),
        sa.Column("classification_verdict", sa.String(length=24), nullable=False),
        sa.Column("nature_verdict", sa.String(length=32), nullable=False),
        sa.Column("nature_expected", sa.String(length=32), nullable=True),
        sa.Column("subtype_verdict", sa.String(length=24), nullable=False),
        sa.Column("subtype_expected", sa.String(length=128), nullable=True),
        sa.Column("segmentation_verdict", sa.String(length=24), nullable=False),
        sa.Column("evidence_verdict", sa.String(length=24), nullable=False),
        sa.Column("root_cause_verdict", sa.String(length=24), nullable=False),
        sa.Column("completeness_verdict", sa.String(length=24), nullable=False),
        sa.Column("overall_verdict", sa.String(length=24), nullable=False),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("is_badcase", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["evaluation_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["feedback_analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "analysis_id", name="uq_human_evaluations_case_analysis"),
    )
    op.create_index("ix_human_evaluations_case", "human_evaluations", ["case_id"])
    op.create_index("ix_human_evaluations_analysis", "human_evaluations", ["analysis_id"])

    op.create_table(
        "evaluation_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("evaluation_id", sa.BigInteger(), nullable=True),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("before_state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after_state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["evaluation_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evaluation_id"], ["human_evaluations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evaluation_events_case_created", "evaluation_events", ["case_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_events_case_created", table_name="evaluation_events")
    op.drop_table("evaluation_events")
    op.drop_index("ix_human_evaluations_analysis", table_name="human_evaluations")
    op.drop_index("ix_human_evaluations_case", table_name="human_evaluations")
    op.drop_table("human_evaluations")
    op.drop_index("ix_evaluation_cases_issue_number", table_name="evaluation_cases")
    op.drop_index("ix_evaluation_cases_status", table_name="evaluation_cases")
    op.drop_table("evaluation_cases")
