"""calibration batch lifecycle

Revision ID: 0010_calibration_lifecycle
Revises: 0009_calibrations
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0010_calibration_lifecycle"
down_revision = "0009_calibrations"
branch_labels = None
depends_on = None


def _inspector():
    return sa.inspect(op.get_bind())


def _has_column(table: str, column: str) -> bool:
    return column in {item["name"] for item in _inspector().get_columns(table)}


def upgrade() -> None:
    if not _has_column("auto_calibration_batches", "superseded_by_batch_id"):
        op.add_column(
            "auto_calibration_batches",
            sa.Column("superseded_by_batch_id", sa.BigInteger(), nullable=True),
        )
        op.create_foreign_key(
            "fk_calibration_batch_superseded",
            "auto_calibration_batches",
            "auto_calibration_batches",
            ["superseded_by_batch_id"],
            ["id"],
            ondelete="SET NULL",
        )
    if not _has_column("auto_calibration_batches", "error_message"):
        op.add_column(
            "auto_calibration_batches",
            sa.Column("error_message", sa.Text(), nullable=True),
        )

    # Historical orphan batches: completed metadata with no calibration rows.
    # Link them to the latest batch of the same method that actually owns rows.
    op.execute(
        """
        UPDATE auto_calibration_batches AS orphan
        SET superseded_by_batch_id = latest.id
        FROM (
            SELECT DISTINCT ON (method_version) method_version, id
            FROM auto_calibration_batches AS candidate
            WHERE EXISTS (
                SELECT 1 FROM auto_evaluation_calibrations AS c
                WHERE c.batch_id = candidate.id
            )
            ORDER BY method_version, id DESC
        ) AS latest
        WHERE orphan.method_version = latest.method_version
          AND orphan.id <> latest.id
          AND orphan.superseded_by_batch_id IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM auto_evaluation_calibrations AS c
              WHERE c.batch_id = orphan.id
          )
        """
    )


def downgrade() -> None:
    if _has_column("auto_calibration_batches", "error_message"):
        op.drop_column("auto_calibration_batches", "error_message")
    if _has_column("auto_calibration_batches", "superseded_by_batch_id"):
        op.drop_constraint(
            "fk_calibration_batch_superseded", "auto_calibration_batches", type_="foreignkey"
        )
        op.drop_column("auto_calibration_batches", "superseded_by_batch_id")
