from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MedicalRecordCreate(BaseModel):
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    appointment_id: Optional[uuid.UUID] = None
    diagnosis: Optional[str] = None
    treatment: Optional[str] = None
    prescription: Optional[List[dict[str, Any]]] = None
    observations: Optional[str] = None
    vitals: Optional[dict[str, Any]] = None
    s3_pdf_key: Optional[str] = None


class MedicalRecordUpdate(BaseModel):
    diagnosis: Optional[str] = None
    treatment: Optional[str] = None
    prescription: Optional[List[dict[str, Any]]] = None
    observations: Optional[str] = None
    vitals: Optional[dict[str, Any]] = None
    s3_pdf_key: Optional[str] = None
    is_signed: Optional[bool] = None

    @field_validator("is_signed")
    @classmethod
    def cannot_unsign(cls, v: Optional[bool]) -> Optional[bool]:
        if v is False:
            raise ValueError("is_signed can only be set to True (records cannot be unsigned).")
        return v


class AppointmentRecordAppend(BaseModel):
    """Lo que se escribe al completar una cita; se agrega al expediente de la cita."""
    diagnosis: Optional[str] = Field(None, max_length=20000)
    treatment: Optional[str] = Field(None, max_length=20000)
    observations: Optional[str] = Field(None, max_length=20000)


class AppointmentRecordAppendResult(BaseModel):
    """No devuelve el contenido del expediente: quien completa puede no ser su doctor."""
    record_id: uuid.UUID
    action: str  # "created" | "appended" | "signed" (firmado: no se tocó)


class MedicalRecordResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    appointment_id: Optional[uuid.UUID]
    diagnosis: Optional[str] = Field(None, alias="diagnosis_enc")
    treatment: Optional[str] = Field(None, alias="treatment_enc")
    prescription: Optional[List[dict[str, Any]]] = Field(None, alias="prescription_enc")
    observations: Optional[str] = Field(None, alias="observations_enc")
    vitals: Optional[dict[str, Any]] = Field(None, alias="vitals_enc")
    s3_pdf_key: Optional[str]
    is_signed: bool
    signed_at: Optional[datetime]
    signed_by_id: Optional[uuid.UUID]
    key_version: int
    voided_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class MedicalRecordListItem(MedicalRecordResponse):
    """En la lista: si está anulado, el dueño ve quién, cuándo y el motivo."""
    voided_by_name: Optional[str] = None
    void_reason: Optional[str] = None


class RecordReason(BaseModel):
    """Motivo obligatorio para anular un expediente o quitarle el archivo."""
    reason: str = Field(..., max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_min(cls, v: str) -> str:
        v = (v or "").strip()
        if len(v) < 5:
            raise ValueError("Escribe el motivo (al menos 5 letras).")
        return v


class PaginatedMedicalRecordResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[MedicalRecordListItem]
