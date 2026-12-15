"""Replace Google-subject dashboard accounts with email/password credentials.

Revision ID: 9c1d2e3f4a5b
Revises: 6f42baf72ea1
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "9c1d2e3f4a5b"
down_revision = "6f42baf72ea1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.alter_column(
            "google_subject",
            new_column_name="email",
            existing_type=sa.String(length=255),
            existing_nullable=False,
            type_=sa.String(length=320),
        )
        batch_op.add_column(
            sa.Column("password_hash", sa.String(length=255), nullable=True)
        )
        batch_op.add_column(sa.Column("name", sa.String(length=200), nullable=True))
        batch_op.add_column(
            sa.Column(
                "failed_login_attempts",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.drop_column("locked_until")
        batch_op.drop_column("failed_login_attempts")
        batch_op.drop_column("name")
        batch_op.drop_column("password_hash")
        batch_op.alter_column(
            "email",
            new_column_name="google_subject",
            existing_type=sa.String(length=320),
            existing_nullable=False,
            type_=sa.String(length=255),
        )
