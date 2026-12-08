"""Stage 4 P4.1: product insight snapshots.

Reads existing feedback analyses and stores a reproducible, rule-based
insight snapshot.  No existing table is modified.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011_insights"
down_revision = "0010_calibration_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "insight_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("method_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="completed"),
        sa.Column("sample_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("excluded_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "totals",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "limitations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("method_version"),
    )

    op.create_table(
        "insight_problems",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("core_problem", sa.Text(), nullable=False),
        sa.Column("module", sa.String(length=80), nullable=False, server_default="其他"),
        sa.Column("issue_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "issue_numbers",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("confidence", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(length=28), nullable=False, server_default="singleton"),
        sa.Column(
            "common_symptoms",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("possible_root_cause", sa.Text(), nullable=True),
        sa.Column("uncertainty", sa.Text(), nullable=True),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("evidence_quality", sa.String(length=20), nullable=False, server_default="weak"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tier", sa.String(length=20), nullable=False, server_default="low"),
        sa.Column("rank", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "score_breakdown",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "rationale",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "missing_dimensions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["run_id"], ["insight_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "slug", name="uq_insight_problem_slug"),
    )
    op.create_index("ix_insight_problem_run", "insight_problems", ["run_id"])
    op.create_index("ix_insight_problem_tier", "insight_problems", ["tier"])

    op.create_table(
        "insight_problem_members",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("problem_id", sa.BigInteger(), nullable=False),
        sa.Column("issue_number", sa.Integer(), nullable=False),
        sa.Column("feedback_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_id", sa.BigInteger(), nullable=False),
        sa.Column("unit_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unit_name", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("role", sa.String(length=30), nullable=False, server_default="member"),
        sa.Column("evidence_quote", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["problem_id"], ["insight_problems.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "problem_id", "issue_number", "unit_index", name="uq_insight_member"
        ),
    )
    op.create_index("ix_insight_member_problem", "insight_problem_members", ["problem_id"])
    op.create_index("ix_insight_member_issue", "insight_problem_members", ["issue_number"])

    op.create_table(
        "insight_themes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("problem_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "issue_numbers",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"
        ),
        sa.Column(
            "examples",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["run_id"], ["insight_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "key", name="uq_insight_theme_key"),
    )
    op.create_index("ix_insight_theme_run", "insight_themes", ["run_id"])

    op.create_table(
        "insight_relations",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("issue_a", sa.Integer(), nullable=False),
        sa.Column("issue_b", sa.Integer(), nullable=False),
        sa.Column(
            "relation", sa.String(length=30), nullable=False, server_default="related_not_same"
        ),
        sa.Column("similarity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["run_id"], ["insight_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "issue_a", "issue_b", name="uq_insight_relation"),
    )
    op.create_index("ix_insight_relation_run", "insight_relations", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_insight_relation_run", table_name="insight_relations")
    op.drop_table("insight_relations")
    op.drop_index("ix_insight_theme_run", table_name="insight_themes")
    op.drop_table("insight_themes")
    op.drop_index("ix_insight_member_issue", table_name="insight_problem_members")
    op.drop_index("ix_insight_member_problem", table_name="insight_problem_members")
    op.drop_table("insight_problem_members")
    op.drop_index("ix_insight_problem_tier", table_name="insight_problems")
    op.drop_index("ix_insight_problem_run", table_name="insight_problems")
    op.drop_table("insight_problems")
    op.drop_table("insight_runs")
