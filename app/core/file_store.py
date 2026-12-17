"""
app/core/file_store.py
──────────────────────────────────────────────────────────────────────────────
Almacén de archivos de expedientes dentro de la base (tabla
medical_record_files), cifrados con AES-256-GCM.

Una sola interfaz (validate / save / load) para que cambiar a otro almacén
(p. ej. Backblaze B2) toque solo este módulo.

Marca en medical_records.s3_pdf_key: "db/<file_id>" → el archivo vive aquí.
Valores anteriores ("uploads/…" o llaves de S3) siguen funcionando por sus
caminos viejos en las rutas.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import HTTPException, status
from sqlalchemy import select

from app.core.crypto import decrypt_bytes, encrypt_bytes
from app.models.medical_record import MedicalRecord
from app.models.medical_record_file import MedicalRecordFile

if TYPE_CHECKING:
    from app.api.deps import ClinicContext

MAX_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_MB = MAX_BYTES // (1024 * 1024)
DB_PREFIX = "db/"

# Firma de los primeros bytes → tipo. No se confía en la extensión ni en el
# Content-Type que manda el navegador.
_SIGNATURES: tuple[tuple[bytes, str, str], ...] = (
    (b"%PDF-", "application/pdf", "pdf"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
)
ALLOWED_TYPES = tuple(t for _, t, _ in _SIGNATURES)


def extension_for(content_type: str) -> str:
    return next((ext for _, t, ext in _SIGNATURES if t == content_type), "bin")


def validate(content: bytes) -> str:
    """Devuelve el content_type detectado o lanza 413/422 con mensaje en español."""
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El archivo está vacío.",
        )
    if len(content) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"El archivo pesa más de {MAX_MB} MB. Reduce su tamaño e intenta de nuevo.",
        )
    for sig, ctype, _ in _SIGNATURES:
        if content.startswith(sig):
            return ctype
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Solo se aceptan archivos PDF, JPG o PNG.",
    )


def is_db_key(key: str | None) -> bool:
    return bool(key) and key.startswith(DB_PREFIX)


async def save(ctx: ClinicContext, record: MedicalRecord, content: bytes) -> MedicalRecordFile:
    """Cifra y guarda (o reemplaza) el archivo del expediente. No hace commit."""
    ctype = validate(content)
    wire, version = encrypt_bytes(content)

    existing = (
        await ctx.db.execute(
            select(MedicalRecordFile).where(
                MedicalRecordFile.clinic_id == ctx.clinic_id,
                MedicalRecordFile.record_id == record.id,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        existing = MedicalRecordFile(clinic_id=ctx.clinic_id, record_id=record.id)
        ctx.db.add(existing)
    existing.content_type = ctype
    existing.size_bytes = len(content)
    existing.data_enc = wire
    existing.key_version = version
    await ctx.db.flush()

    record.s3_pdf_key = f"{DB_PREFIX}{existing.id}"
    return existing


async def load(ctx: ClinicContext, record: MedicalRecord) -> tuple[bytes, str]:
    """Devuelve (bytes en claro, content_type) del archivo del expediente."""
    f = (
        await ctx.db.execute(
            select(MedicalRecordFile).where(
                MedicalRecordFile.clinic_id == ctx.clinic_id,
                MedicalRecordFile.record_id == record.id,
            )
        )
    ).scalar_one_or_none()
    if f is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este expediente no tiene archivo adjunto.",
        )
    return decrypt_bytes(f.data_enc), f.content_type
