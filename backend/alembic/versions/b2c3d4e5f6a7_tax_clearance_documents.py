"""Add document storage columns to tax_clearance_certificates.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-21
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("tax_clearance_certificates") as batch_op:
        batch_op.add_column(
            sa.Column("document_filename", sa.String(length=255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("document_content_type", sa.String(length=100), nullable=True)
        )
        batch_op.add_column(
            sa.Column("document_bytes", sa.LargeBinary(), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("tax_clearance_certificates") as batch_op:
        batch_op.drop_column("document_bytes")
        batch_op.drop_column("document_content_type")
        batch_op.drop_column("document_filename")
