"""anular expedientes (NOM-004: no se borran)

- medical_records.voided_at / voided_by_id / void_reason_enc: un expediente
  anulado se oculta de la lista pero sigue en la base.
- Índice para la lista del paciente sin anulados.

Revision ID: cac1136843fe
Revises: c1d2e3f4a5b6
Create Date: 2026-12-18 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "cac1136843fe"
down_revision: Union[str, Sequence[str], None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("medical_records", sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("medical_records", sa.Column("voided_by_id", sa.UUID(), nullable=True))
    op.add_column("medical_records", sa.Column("void_reason_enc", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_medical_records_voided_by_id_users",
        "medical_records", "users",
        ["voided_by_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_medrecords_clinic_patient_voided",
        "medical_records",
        ["clinic_id", "patient_id", "voided_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_medrecords_clinic_patient_voided", table_name="medical_records")
    op.drop_constraint("fk_medical_records_voided_by_id_users", "medical_records", type_="foreignkey")
    op.drop_column("medical_records", "void_reason_enc")
    op.drop_column("medical_records", "voided_by_id")
    op.drop_column("medical_records", "voided_at")
