"""Stage 3.11-B: offline calibration of Stage 3.10 auto evaluations.

Adds two tables.  Stage 3.10 results are preserved verbatim; calibration rows
are a separate, method-versioned interpretation derived without model calls.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_calibrations"
down_revision = "0008_auto_evaluations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auto_calibration_batches",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("method_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="completed"),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("evaluable_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("partial_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("not_evaluable_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("needs_review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("changed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "auto_evaluation_calibrations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("result_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_id", sa.BigInteger(), nullable=False),
        sa.Column("method_version", sa.String(length=40), nullable=False),
        sa.Column("dimensions", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("overall_verdict", sa.String(length=24), nullable=False),
        sa.Column("needs_human_review", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("evaluability", sa.String(length=20), nullable=False, server_default="evaluable"),
        sa.Column("reason_codes", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("evidence_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("subtype_original", sa.String(length=200), nullable=True),
        sa.Column("subtype_normalized", sa.String(length=80), nullable=True),
        sa.Column("subtype_label", sa.String(length=80), nullable=True),
        sa.Column("subtype_mapping_confidence", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["auto_calibration_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["result_id"], ["auto_evaluation_results.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["feedback_analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("result_id", "method_version", name="uq_calibration_result_method"),
    )
    op.create_index("ix_calibration_batch", "auto_evaluation_calibrations", ["batch_id"])
    op.create_index("ix_calibration_analysis", "auto_evaluation_calibrations", ["analysis_id"])
    op.create_index(
        "ix_calibration_needs_review", "auto_evaluation_calibrations", ["needs_human_review"]
    )


def downgrade() -> None:
    op.drop_index("ix_calibration_needs_review", table_name="auto_evaluation_calibrations")
    op.drop_index("ix_calibration_analysis", table_name="auto_evaluation_calibrations")
    op.drop_index("ix_calibration_batch", table_name="auto_evaluation_calibrations")
    op.drop_table("auto_evaluation_calibrations")
    op.drop_table("auto_calibration_batches")
