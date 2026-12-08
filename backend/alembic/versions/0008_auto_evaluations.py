"""Stage 3.10: automatic evaluation (rules + LLM-as-a-judge).

Automatic results are stored separately from human evaluations and never
modify feedback_items or feedback_analyses.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_auto_evaluations"
down_revision = "0007_evaluations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auto_evaluation_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("mode", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("judge_provider", sa.String(length=40), nullable=False, server_default="openai_compat"),
        sa.Column("judge_model", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("prompt_version", sa.String(length=40), nullable=False, server_default="auto-eval-v1"),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_auto_evaluation_runs_created", "auto_evaluation_runs", ["created_at"])
    op.create_index("ix_auto_evaluation_runs_status", "auto_evaluation_runs", ["status"])

    op.create_table(
        "auto_evaluation_results",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_id", sa.BigInteger(), nullable=False),
        sa.Column("feedback_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("skip_reason", sa.String(length=200), nullable=True),
        sa.Column("dimensions", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("rule_findings", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("overall_verdict", sa.String(length=24), nullable=True),
        sa.Column("overall_basis", sa.Text(), nullable=True),
        sa.Column("confidence", sa.String(length=16), nullable=True),
        sa.Column("needs_human_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_badcase", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("judge_raw_output", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["auto_evaluation_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["feedback_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["feedback_id"], ["feedback_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "analysis_id", name="uq_auto_eval_run_analysis"),
    )
    op.create_index("ix_auto_eval_results_analysis", "auto_evaluation_results", ["analysis_id"])
    op.create_index("ix_auto_eval_results_run_status", "auto_evaluation_results", ["run_id", "status"])
    op.create_index(
        "ix_auto_eval_results_needs_review", "auto_evaluation_results", ["needs_human_review"]
    )


def downgrade() -> None:
    op.drop_index("ix_auto_eval_results_needs_review", table_name="auto_evaluation_results")
    op.drop_index("ix_auto_eval_results_run_status", table_name="auto_evaluation_results")
    op.drop_index("ix_auto_eval_results_analysis", table_name="auto_evaluation_results")
    op.drop_table("auto_evaluation_results")
    op.drop_index("ix_auto_evaluation_runs_status", table_name="auto_evaluation_runs")
    op.drop_index("ix_auto_evaluation_runs_created", table_name="auto_evaluation_runs")
    op.drop_table("auto_evaluation_runs")
