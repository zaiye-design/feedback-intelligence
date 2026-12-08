"""Stage 3.7: feedback nature dimension for analyses.

Adds ``feedback_analyses.feedback_nature`` (nullable, additive) so that the
product problem type and the issue's task nature are stored separately.
Existing rows stay valid and read as null (legacy/未标注).

Revision ID: 0006_feedback_nature
Revises: 0005_analysis_usage
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_feedback_nature"
down_revision = "0005_analysis_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "feedback_analyses",
        sa.Column("feedback_nature", sa.String(length=32), nullable=True),
    )
    op.create_index(
        "ix_feedback_analyses_feedback_nature",
        "feedback_analyses",
        ["feedback_nature"],
    )


def downgrade() -> None:
    op.drop_index("ix_feedback_analyses_feedback_nature", table_name="feedback_analyses")
    op.drop_column("feedback_analyses", "feedback_nature")
