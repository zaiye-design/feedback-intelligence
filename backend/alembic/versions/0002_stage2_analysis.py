"""stage 2: analysis runs, per-item progress and feedback analyses

Revision ID: 0002_stage2_analysis
Revises: 0001_initial
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_stage2_analysis"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="single"),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("model", sa.String(length=128), nullable=False, server_default="unknown"),
        sa.Column("prompt_version", sa.String(length=32), nullable=False, server_default="stage2-v1"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_runs_created_at", "analysis_runs", ["created_at"])
    op.create_index("ix_analysis_runs_status", "analysis_runs", ["status"])

    op.create_table(
        "feedback_analyses",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("feedback_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_run_id", sa.BigInteger(), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=False, server_default="stage2-v1"),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("model", sa.String(length=128), nullable=False, server_default="unknown"),
        sa.Column("analysis_status", sa.String(length=16), nullable=False, server_default="success"),
        sa.Column("feedback_type", sa.String(length=64), nullable=True),
        sa.Column("feedback_subtype", sa.String(length=128), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("core_problem", sa.Text(), nullable=True),
        sa.Column(
            "structured_result",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("raw_model_output", sa.Text(), nullable=True),
        sa.Column(
            "evidence_validation_status",
            sa.String(length=24),
            nullable=False,
            server_default="unknown",
        ),
        sa.Column("evidence_validation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("review_status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("reviewed_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column(
            "review_history",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["feedback_id"],
            ["feedback_items.id"],
            name="fk_feedback_analyses_feedback",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["analysis_runs.id"],
            name="fk_feedback_analyses_run",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_feedback_analyses_feedback_created",
        "feedback_analyses",
        ["feedback_id", "created_at"],
    )
    op.create_index(
        "ix_feedback_analyses_review_status", "feedback_analyses", ["review_status"]
    )
    op.create_index("ix_feedback_analyses_run", "feedback_analyses", ["analysis_run_id"])

    op.create_table(
        "analysis_run_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("feedback_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name="fk_analysis_run_items_run",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["feedback_id"],
            ["feedback_items.id"],
            name="fk_analysis_run_items_feedback",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["feedback_analyses.id"],
            name="fk_analysis_run_items_analysis",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "feedback_id", name="uq_analysis_run_items_run_feedback"),
    )
    op.create_index(
        "ix_analysis_run_items_run_status", "analysis_run_items", ["run_id", "status"]
    )
    op.create_index("ix_analysis_run_items_feedback", "analysis_run_items", ["feedback_id"])


def downgrade() -> None:
    op.drop_table("analysis_run_items")
    op.drop_table("feedback_analyses")
    op.drop_table("analysis_runs")
