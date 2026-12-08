"""Stage 3.5: web-managed model provider configuration.

Revision ID: 0004_ai_provider_configs
Revises: 0003_clusters
Create Date: 2026-12-04

Additive only: stores the encrypted DeepSeek / OpenAI-compatible configuration
saved from the settings page. Existing feedback, analyses and clusters are not
touched.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_ai_provider_configs"
down_revision = "0003_clusters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_provider_configs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("key_scheme", sa.String(length=16), nullable=False),
        sa.Column("key_masked", sa.String(length=64), nullable=False),
        sa.Column("timeout_seconds", sa.Float(), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_test_ok", sa.Boolean(), nullable=True),
        sa.Column("last_test_message", sa.Text(), nullable=True),
        sa.Column("last_test_model", sa.String(length=200), nullable=True),
        sa.Column("last_test_latency_ms", sa.Integer(), nullable=True),
        sa.Column("last_test_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_test_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_provider_configs_enabled",
        "ai_provider_configs",
        ["is_enabled", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_provider_configs_enabled", table_name="ai_provider_configs")
    op.drop_table("ai_provider_configs")
