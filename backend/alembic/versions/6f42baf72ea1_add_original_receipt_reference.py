"""add original receipt reference

Revision ID: 6f42baf72ea1
Revises: d8177252632d
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6f42baf72ea1"
down_revision: str | Sequence[str] | None = "d8177252632d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("receipts") as batch_op:
        batch_op.add_column(sa.Column("original_receipt_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_receipts_original_receipt_id_receipts",
            "receipts",
            ["original_receipt_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_receipts_original_receipt_id", ["original_receipt_id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("receipts") as batch_op:
        batch_op.drop_index("ix_receipts_original_receipt_id")
        batch_op.drop_constraint(
            "fk_receipts_original_receipt_id_receipts", type_="foreignkey"
        )
        batch_op.drop_column("original_receipt_id")
