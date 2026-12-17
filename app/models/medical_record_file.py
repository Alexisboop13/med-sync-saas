"""
app/models/medical_record_file.py
──────────────────────────────────────────────────────────────────────────────
MedicalRecordFile — archivo adjunto de un expediente (PDF, JPG o PNG).

Se guarda en la propia base (Neon) porque el plan gratis de Render no tiene
disco persistente ni S3 configurado:
  • `data_enc` es el archivo cifrado con AES-256-GCM (app/core/crypto.py →
    encrypt_bytes), con las mismas llaves que el resto de los campos `_enc`.
    Neon solo ve bytes cifrados.
  • Un archivo por expediente (`record_id` único); subir otro lo reemplaza.
  • Límite de tamaño y tipos permitidos: app/core/file_store.py.
  • Solo se lee a través del backend (permisos + auditoría), nunca con un
    enlace público.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, LargeBinary, SmallInteger, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TenantBase

if TYPE_CHECKING:
    from app.models.medical_record import MedicalRecord


class MedicalRecordFile(TenantBase):
    __tablename__ = "medical_record_files"

    record_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("medical_records.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    content_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        comment="application/pdf | image/jpeg | image/png (detectado por contenido).",
    )

    size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Tamaño del archivo original, sin cifrar.",
    )

    data_enc: Mapped[bytes] = mapped_column(
        LargeBinary,
        nullable=False,
        comment="version(1) | iv(12) | ciphertext+tag — ver crypto.encrypt_bytes.",
    )

    key_version: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        default=0,
        server_default="0",
    )

    record: Mapped["MedicalRecord"] = relationship(
        "MedicalRecord",
        back_populates="file",
        lazy="select",
    )
