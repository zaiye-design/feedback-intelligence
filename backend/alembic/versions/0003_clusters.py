"""Stage 3: cross-issue problem clustering tables.

Revision ID: 0003_clusters
Revises: 0002_stage2_analysis
Create Date: 2026-12-03

Adds cluster runs, clusters, memberships and an append-only review trail.
Stage 1/2 tables are untouched; the migration is additive only.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_clusters"
down_revision = "0002_stage2_analysis"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cluster_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("total_items", sa.Integer(), nullable=False),
        sa.Column("processed_items", sa.Integer(), nullable=False),
        sa.Column("candidate_count", sa.Integer(), nullable=False),
        sa.Column("algorithm", sa.String(length=64), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_cluster_runs_idempotency_key"),
    )
    op.create_index("ix_cluster_runs_created_at", "cluster_runs", ["created_at"])
    op.create_index("ix_cluster_runs_status", "cluster_runs", ["status"])

    op.create_table(
        "issue_clusters",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("generation_method", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("cluster_run_id", sa.BigInteger(), nullable=True),
        sa.Column("feedback_type", sa.String(length=64), nullable=True),
        sa.Column("member_count", sa.Integer(), nullable=False),
        sa.Column("feedback_count", sa.Integer(), nullable=False),
        sa.Column("avg_similarity", sa.Float(), nullable=True),
        sa.Column("doubts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["cluster_run_id"], ["cluster_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_issue_clusters_status", "issue_clusters", ["status"])
    op.create_index("ix_issue_clusters_feedback_type", "issue_clusters", ["feedback_type"])
    op.create_index("ix_issue_clusters_run", "issue_clusters", ["cluster_run_id"])
    op.create_index("ix_issue_clusters_created_at", "issue_clusters", ["created_at"])

    op.create_table(
        "cluster_memberships",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("cluster_id", sa.BigInteger(), nullable=False),
        sa.Column("feedback_id", sa.BigInteger(), nullable=False),
        sa.Column("analysis_id", sa.BigInteger(), nullable=True),
        sa.Column("problem_unit_index", sa.Integer(), nullable=False),
        sa.Column("similarity_score", sa.Float(), nullable=True),
        sa.Column("relationship_type", sa.String(length=32), nullable=False),
        sa.Column("membership_status", sa.String(length=16), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("unit_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["cluster_id"], ["issue_clusters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["feedback_id"], ["feedback_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_id"], ["feedback_analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "cluster_id",
            "feedback_id",
            "analysis_id",
            "problem_unit_index",
            name="uq_cluster_membership_unit",
        ),
    )
    op.create_index("ix_cluster_memberships_cluster", "cluster_memberships", ["cluster_id"])
    op.create_index("ix_cluster_memberships_feedback", "cluster_memberships", ["feedback_id"])
    op.create_index(
        "uq_confirmed_membership_unit",
        "cluster_memberships",
        ["feedback_id", "analysis_id", "problem_unit_index"],
        unique=True,
        postgresql_where=sa.text("membership_status = 'confirmed'"),
    )

    op.create_table(
        "cluster_review_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("cluster_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("before_state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after_state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["cluster_id"], ["issue_clusters.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_cluster_review_events_cluster", "cluster_review_events", ["cluster_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_cluster_review_events_cluster", table_name="cluster_review_events")
    op.drop_table("cluster_review_events")
    op.drop_index("uq_confirmed_membership_unit", table_name="cluster_memberships")
    op.drop_index("ix_cluster_memberships_feedback", table_name="cluster_memberships")
    op.drop_index("ix_cluster_memberships_cluster", table_name="cluster_memberships")
    op.drop_table("cluster_memberships")
    op.drop_index("ix_issue_clusters_created_at", table_name="issue_clusters")
    op.drop_index("ix_issue_clusters_run", table_name="issue_clusters")
    op.drop_index("ix_issue_clusters_feedback_type", table_name="issue_clusters")
    op.drop_index("ix_issue_clusters_status", table_name="issue_clusters")
    op.drop_table("issue_clusters")
    op.drop_index("ix_cluster_runs_status", table_name="cluster_runs")
    op.drop_index("ix_cluster_runs_created_at", table_name="cluster_runs")
    op.drop_table("cluster_runs")
