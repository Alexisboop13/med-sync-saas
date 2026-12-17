"""add feedback_reports table and users.is_superadmin

- feedback_reports: caja de "Reportar falla o idea" (texto cifrado).
- users.is_superadmin: marca del panel /admin; solo la pone
  scripts/make_superadmin.py (ningún endpoint la escribe).

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-12-16 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

import app.db.types

revision: str = "b9c0d1e2f3a4"
down_revision: Union[str, Sequence[str], None] = "a8b9c0d1e2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_superadmin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    op.create_table(
        "feedback_reports",
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("body_enc", app.db.types.EncryptedString(), nullable=False),
        sa.Column("screen", sa.String(length=80), nullable=True),
        sa.Column("user_agent", sa.String(length=300), nullable=True),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="new", nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("clinic_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_feedback_reports_clinic_id", "feedback_reports", ["clinic_id"])
    op.create_index("ix_feedback_reports_user_id", "feedback_reports", ["user_id"])
    op.create_index("ix_feedback_clinic_status_created", "feedback_reports", ["clinic_id", "status", "created_at"])
    op.create_index("ix_feedback_status_created", "feedback_reports", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_feedback_status_created", table_name="feedback_reports")
    op.drop_index("ix_feedback_clinic_status_created", table_name="feedback_reports")
    op.drop_index("ix_feedback_reports_user_id", table_name="feedback_reports")
    op.drop_index("ix_feedback_reports_clinic_id", table_name="feedback_reports")
    op.drop_table("feedback_reports")
    op.drop_column("users", "is_superadmin")
