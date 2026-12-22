"""teléfono y WhatsApp del consultorio

- clinics.phone_enc / clinics.whatsapp_enc (cifrados, 10 dígitos de México).
  Se muestran al paciente en "Gestionar mi cita" para llamar o escribir.

Revision ID: d2e3f4a5b6c7
Revises: cac1136843fe
Create Date: 2026-12-22 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, Sequence[str], None] = "cac1136843fe"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("clinics", sa.Column("phone_enc", sa.Text(), nullable=True))
    op.add_column("clinics", sa.Column("whatsapp_enc", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("clinics", "whatsapp_enc")
    op.drop_column("clinics", "phone_enc")
