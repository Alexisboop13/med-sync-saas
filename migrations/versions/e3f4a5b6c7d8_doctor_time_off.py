"""días bloqueados del doctor (vacaciones, congreso, festivo)

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-12-22 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision: str = "e3f4a5b6c7d8"
down_revision: Union[str, Sequence[str], None] = "d2e3f4a5b6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "doctor_time_off",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("clinic_id", PGUUID(as_uuid=True), sa.ForeignKey("clinics.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doctor_id", PGUUID(as_uuid=True), sa.ForeignKey("doctors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("reason_enc", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.CheckConstraint("ends_on >= starts_on", name="ck_doctor_time_off_range"),
    )
    op.create_index("ix_doctor_time_off_clinic_id", "doctor_time_off", ["clinic_id"])
    op.create_index(
        "ix_doctor_time_off_doctor_dates", "doctor_time_off",
        ["clinic_id", "doctor_id", "starts_on", "ends_on"],
    )


def downgrade() -> None:
    op.drop_index("ix_doctor_time_off_doctor_dates", table_name="doctor_time_off")
    op.drop_index("ix_doctor_time_off_clinic_id", table_name="doctor_time_off")
    op.drop_table("doctor_time_off")
