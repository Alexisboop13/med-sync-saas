from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AnyStaff, DoctorOrAbove, OwnerOnly, TenantContext, ClinicContext, Role
from app.core import file_store, s3
from app.core.config import settings
from app.core.limiter import limiter
from app.core.crypto import _load_keyring, decrypt as _decrypt_text, encrypt as _encrypt_text
from app.models.audit_log import EventType
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.medical_record import MedicalRecord
from app.models.medical_record_file import MedicalRecordFile
from app.models.user import User
from app.models.patient import Patient
from app.services.audit import log_audit
from app.schemas.medical_record import (
    AppointmentRecordAppend,
    AppointmentRecordAppendResult,
    MedicalRecordCreate,
    MedicalRecordListItem,
    MedicalRecordResponse,
    MedicalRecordUpdate,
    PaginatedMedicalRecordResponse,
    RecordReason,
)


router = APIRouter(prefix="/medical-records", tags=["Medical Records"])

_ENC_FIELD_MAP = {
    "diagnosis": "diagnosis_enc",
    "treatment": "treatment_enc",
    "prescription": "prescription_enc",
    "observations": "observations_enc",
    "vitals": "vitals_enc",
}


def _key_version() -> int:
    ring = _load_keyring()
    return max(ring)


async def _get_doctor_for_user(ctx: ClinicContext, user_id: uuid.UUID) -> Optional[Doctor]:
    result = await ctx.db.execute(
        select(Doctor).where(
            Doctor.clinic_id == ctx.clinic_id,
            Doctor.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


def _assert_not_voided(record: MedicalRecord) -> None:
    """Un expediente anulado no se modifica (primero hay que restaurarlo)."""
    if record.voided_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Este expediente está anulado.")


def _hide_voided_from_non_owner(record: MedicalRecord, current_user) -> None:
    """Solo el dueño ve un expediente anulado; para los demás no existe."""
    if record.voided_at is not None and current_user.role != Role.OWNER:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expediente no encontrado.")


def _user_name(value: Optional[str]) -> Optional[str]:
    """Nombre de User: el registro lo cifra a mano y la columna lo vuelve a cifrar
    (deuda anotada), así que puede quedar una capa por quitar. Mismo criterio que
    admin._user_field: si no hay capa extra, el valor ya es el nombre."""
    if not value:
        return None
    try:
        return _decrypt_text(value)
    except Exception:
        return value


def _reason_audit(reason: str) -> dict:
    """El motivo puede traer datos del paciente: en el audit va cifrado, nunca en claro."""
    ct, ver = _encrypt_text(reason)
    return {"reason_enc": ct, "reason_key_version": ver, "masked_fields": ["reason_enc"]}


async def _assert_can_access(ctx: ClinicContext, record: MedicalRecord, current_user) -> None:
    if current_user.role == Role.OWNER:
        return
    doctor = await _get_doctor_for_user(ctx, current_user.id)
    if doctor is None or record.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes ver los expedientes donde eres el doctor asignado.",
        )


@router.post("", response_model=MedicalRecordResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("100/minute")
async def create_medical_record(
    request: Request,
    body: MedicalRecordCreate,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    patient_result = await ctx.db.execute(
        select(Patient).where(
            Patient.clinic_id == ctx.clinic_id,
            Patient.id == body.patient_id,
            Patient.is_active.is_(True),
        )
    )
    if patient_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paciente no encontrado.")

    doctor_result = await ctx.db.execute(
        select(Doctor).where(
            Doctor.clinic_id == ctx.clinic_id,
            Doctor.id == body.doctor_id,
        )
    )
    if doctor_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor no encontrado.")

    if body.appointment_id is not None:
        dup = await ctx.db.execute(
            select(MedicalRecord.id).where(
                MedicalRecord.clinic_id == ctx.clinic_id,
                MedicalRecord.appointment_id == body.appointment_id,
            )
        )
        if dup.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esta cita ya tiene un expediente.",
            )

    record = MedicalRecord(
        clinic_id=ctx.clinic_id,
        patient_id=body.patient_id,
        doctor_id=body.doctor_id,
        appointment_id=body.appointment_id,
        diagnosis_enc=body.diagnosis,
        treatment_enc=body.treatment,
        prescription_enc=body.prescription,
        observations_enc=body.observations,
        vitals_enc=body.vitals,
        s3_pdf_key=body.s3_pdf_key,
        key_version=_key_version(),
    )
    ctx.db.add(record)
    await ctx.db.flush()
    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_CREATED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record.id,
        source=request.url.path,
        data={
            "actor_role": current_user.role,
            "patient_id": str(body.patient_id),
            "doctor_id": str(body.doctor_id),
            "masked_fields": list(_ENC_FIELD_MAP.values()),
        },
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    await ctx.db.refresh(record)
    return record


@router.get("", response_model=PaginatedMedicalRecordResponse)
@limiter.limit("100/minute")
async def list_medical_records(
    request: Request,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
    patient_id: Optional[uuid.UUID] = Query(None),
    appointment_id: Optional[uuid.UUID] = Query(None),
    include_voided: bool = Query(False, description="Solo el dueño: incluir los anulados."),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    if include_voided and current_user.role != Role.OWNER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo el dueño puede ver los expedientes anulados.")

    base_filters = [MedicalRecord.clinic_id == ctx.clinic_id]
    if not include_voided:
        base_filters.append(MedicalRecord.voided_at.is_(None))

    if current_user.role != Role.OWNER:
        doctor = await _get_doctor_for_user(ctx, current_user.id)
        if doctor is None:
            return {"total": 0, "limit": limit, "offset": offset, "items": []}
        base_filters.append(MedicalRecord.doctor_id == doctor.id)

    if patient_id is not None:
        base_filters.append(MedicalRecord.patient_id == patient_id)
    if appointment_id is not None:
        base_filters.append(MedicalRecord.appointment_id == appointment_id)

    total = (
        await ctx.db.execute(select(func.count()).select_from(MedicalRecord).where(*base_filters))
    ).scalar_one()

    items = (
        await ctx.db.execute(
            select(MedicalRecord)
            .where(*base_filters)
            .order_by(MedicalRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    # Anulados (solo llegan aquí para el dueño): quién lo anuló y el motivo.
    voider_ids = {r.voided_by_id for r in items if r.voided_at is not None and r.voided_by_id}
    names: dict = {}
    if voider_ids:
        rows = await ctx.db.execute(
            select(User.id, User.full_name_enc).where(
                User.clinic_id == ctx.clinic_id,
                User.id.in_(voider_ids),
            )
        )
        names = {uid: _user_name(name) for uid, name in rows.all()}
    out = []
    for r in items:
        item = MedicalRecordListItem.model_validate(r)
        if r.voided_at is not None:
            item.voided_by_name = names.get(r.voided_by_id)
            item.void_reason = r.void_reason_enc
        out.append(item)

    return {"total": total, "limit": limit, "offset": offset, "items": out}


@router.get("/storage-status")
@limiter.limit("100/minute")
async def storage_status(request: Request, ctx: TenantContext, _: AnyStaff):
    """Si se pueden adjuntar archivos y con qué límite (lo usa el formulario)."""
    return {
        "enabled": True,
        "max_mb": file_store.MAX_MB,
        "types": list(file_store.ALLOWED_TYPES),
    }


@router.post(
    "/by-appointment/{appointment_id}/append",
    response_model=AppointmentRecordAppendResult,
)
@limiter.limit("100/minute")
async def append_to_appointment_record(
    request: Request,
    appointment_id: uuid.UUID,
    body: AppointmentRecordAppend,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    """Al completar una cita: agrega diagnóstico/tratamiento/notas al expediente de
    esa cita, o lo crea si no hay. Cualquier doctor que pueda completar la cita puede
    agregar (solo agregar: no se devuelve ni se reemplaza lo que ya había). Si el
    expediente está firmado no se toca y se responde action="signed"."""
    adds = {
        f: v.strip() for f, v in body.model_dump().items()
        if isinstance(v, str) and v.strip()
    }
    if not adds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Escribe diagnóstico, tratamiento o notas.",
        )

    # Bloquea la cita para que dos envíos a la vez no creen dos expedientes.
    appt = (
        await ctx.db.execute(
            select(Appointment)
            .where(Appointment.clinic_id == ctx.clinic_id, Appointment.id == appointment_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if appt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cita no encontrada.")

    record = (
        await ctx.db.execute(
            select(MedicalRecord)
            .where(
                MedicalRecord.clinic_id == ctx.clinic_id,
                MedicalRecord.appointment_id == appointment_id,
            )
            .order_by(MedicalRecord.created_at.asc())
            .limit(1)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if record is not None and record.voided_at is not None:
        await ctx.db.rollback()  # suelta los bloqueos; no se escribió nada
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El expediente de esta cita está anulado. Pide al dueño que lo restaure para agregar notas.",
        )

    if record is not None and record.is_signed:
        signed_id = record.id  # leerlo antes: tras el rollback el objeto queda expirado
        await ctx.db.rollback()  # suelta los bloqueos; no se escribió nada
        return {"record_id": signed_id, "action": "signed"}

    if record is None:
        record = MedicalRecord(
            clinic_id=ctx.clinic_id,
            patient_id=appt.patient_id,
            doctor_id=appt.doctor_id,
            appointment_id=appointment_id,
            diagnosis_enc=adds.get("diagnosis"),
            treatment_enc=adds.get("treatment"),
            observations_enc=adds.get("observations"),
            key_version=_key_version(),
        )
        ctx.db.add(record)
        await ctx.db.flush()
        action, event = "created", EventType.RECORD_CREATED
    else:
        for field, text in adds.items():
            enc_field = _ENC_FIELD_MAP[field]
            prev = getattr(record, enc_field)
            setattr(record, enc_field, f"{prev}\n{text}" if prev else text)
        record.key_version = _key_version()
        action, event = "appended", EventType.RECORD_UPDATED

    await log_audit(
        ctx.db,
        event_type=event,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record.id,
        source=request.url.path,
        data={
            "actor_role": current_user.role,
            "via": "appointment_complete",
            "appointment_id": str(appointment_id),
            "appended_fields": list(adds.keys()),
            "masked_fields": [_ENC_FIELD_MAP[f] for f in adds],
        },
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    return {"record_id": record.id, "action": action}


@router.get("/{record_id}", response_model=MedicalRecordResponse)
@limiter.limit("100/minute")
async def get_medical_record(
    request: Request,
    record_id: uuid.UUID,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    result = await ctx.db.execute(
        select(MedicalRecord).where(
            MedicalRecord.clinic_id == ctx.clinic_id,
            MedicalRecord.id == record_id,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expediente no encontrado.")

    await _assert_can_access(ctx, record, current_user)
    _hide_voided_from_non_owner(record, current_user)
    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_VIEWED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={"actor_role": current_user.role},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        commit=True,
    )
    return record


@router.put("/{record_id}", response_model=MedicalRecordResponse)
@limiter.limit("100/minute")
async def update_medical_record(
    request: Request,
    record_id: uuid.UUID,
    body: MedicalRecordUpdate,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    result = await ctx.db.execute(
        select(MedicalRecord).where(
            MedicalRecord.clinic_id == ctx.clinic_id,
            MedicalRecord.id == record_id,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expediente no encontrado.")

    await _assert_can_access(ctx, record, current_user)
    _hide_voided_from_non_owner(record, current_user)
    _assert_not_voided(record)

    if record.is_signed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un expediente firmado ya no se puede modificar.",
        )

    updates = body.model_dump(exclude_unset=True)

    if updates.get("is_signed") is True:
        record.is_signed = True
        record.signed_at = datetime.now(timezone.utc)
        record.signed_by_id = current_user.id
        updates.pop("is_signed")

    for field, enc_field in _ENC_FIELD_MAP.items():
        if field in updates:
            setattr(record, enc_field, updates[field])

    if "s3_pdf_key" in updates:
        record.s3_pdf_key = updates["s3_pdf_key"]

    record.key_version = _key_version()
    was_signed = record.is_signed and "is_signed" in body.model_dump(exclude_unset=True)
    changed_fields = list(updates.keys())
    masked = [_ENC_FIELD_MAP[f] for f in changed_fields if f in _ENC_FIELD_MAP]
    _event = EventType.RECORD_SIGNED if was_signed else EventType.RECORD_UPDATED
    await log_audit(
        ctx.db,
        event_type=_event,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={
            "actor_role": current_user.role,
            "changed_fields": changed_fields,
            "masked_fields": masked,
        },
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    await ctx.db.refresh(record)
    return record


@router.delete("/{record_id}", status_code=status.HTTP_405_METHOD_NOT_ALLOWED)
@limiter.limit("100/minute")
async def delete_medical_record(
    request: Request,
    record_id: uuid.UUID,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    """NOM-004: los expedientes no se borran. Para corregir uno se anula
    (POST /{id}/void), y el dueño puede restaurarlo."""
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail="Los expedientes no se borran; usa Anular.",
    )


@router.post("/{record_id}/void", response_model=MedicalRecordResponse)
@limiter.limit("100/minute")
async def void_medical_record(
    request: Request,
    record_id: uuid.UUID,
    body: RecordReason,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    """Anula el expediente: deja de verse en la lista, pero sigue en la base."""
    record = await _fetch_and_authorize(record_id, ctx, current_user)
    _assert_not_voided(record)

    record.voided_at = datetime.now(timezone.utc)
    record.voided_by_id = current_user.id
    record.void_reason_enc = body.reason
    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_VOIDED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={"actor_role": current_user.role, **_reason_audit(body.reason)},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    await ctx.db.refresh(record)
    return record


@router.post("/{record_id}/restore", response_model=MedicalRecordResponse)
@limiter.limit("100/minute")
async def restore_medical_record(
    request: Request,
    record_id: uuid.UUID,
    ctx: TenantContext,
    current_user: OwnerOnly,
):
    """Solo el dueño. El motivo de la anulación se queda en el audit."""
    record = await _fetch_and_authorize(record_id, ctx, current_user)
    if record.voided_at is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Este expediente no está anulado.")

    record.voided_at = None
    record.voided_by_id = None
    record.void_reason_enc = None
    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_RESTORED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={"actor_role": current_user.role},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    await ctx.db.refresh(record)
    return record


@router.delete("/{record_id}/file", response_model=MedicalRecordResponse)
@limiter.limit("100/minute")
async def remove_record_file(
    request: Request,
    record_id: uuid.UUID,
    body: RecordReason,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
):
    """Quita solo el archivo adjunto (se borra de verdad); el expediente se queda."""
    record = await _fetch_and_authorize(record_id, ctx, current_user)
    _assert_not_voided(record)
    if record.is_signed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un expediente firmado ya no se puede modificar.",
        )
    if not record.s3_pdf_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Este expediente no tiene archivo adjunto.")
    if not file_store.is_db_key(record.s3_pdf_key):
        # Archivos viejos (S3/disco): no hay en uso; no se tocan desde aquí.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Este archivo no se puede quitar desde la app.")

    f = (
        await ctx.db.execute(
            select(MedicalRecordFile).where(
                MedicalRecordFile.clinic_id == ctx.clinic_id,
                MedicalRecordFile.record_id == record.id,
            )
        )
    ).scalar_one_or_none()
    info = {"content_type": f.content_type, "size_bytes": f.size_bytes} if f else {}
    if f is not None:
        await ctx.db.delete(f)
    record.s3_pdf_key = None
    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_FILE_REMOVED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={"actor_role": current_user.role, **info, **_reason_audit(body.reason)},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    await ctx.db.refresh(record)
    return record


async def _fetch_and_authorize(
    record_id: uuid.UUID, ctx: ClinicContext, current_user
) -> MedicalRecord:
    result = await ctx.db.execute(
        select(MedicalRecord).where(
            MedicalRecord.clinic_id == ctx.clinic_id,
            MedicalRecord.id == record_id,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expediente no encontrado.")
    await _assert_can_access(ctx, record, current_user)
    return record


@router.post("/{record_id}/upload", response_model=MedicalRecordResponse)
@limiter.limit("10/minute")
async def upload_pdf(
    request: Request,
    record_id: uuid.UUID,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
    file: UploadFile = File(...),
):
    record = await _fetch_and_authorize(record_id, ctx, current_user)
    _hide_voided_from_non_owner(record, current_user)
    _assert_not_voided(record)

    # Lee como máximo 1 byte más que el límite: basta para rechazar archivos grandes
    # sin cargarlos completos en memoria. El tipo se detecta por contenido (file_store).
    content = await file.read(file_store.MAX_BYTES + 1)
    stored = await file_store.save(ctx, record, content)
    key = record.s3_pdf_key

    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_PDF_UPLOADED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={"actor_role": current_user.role, "storage": "db", "content_type": stored.content_type,
              "size_bytes": stored.size_bytes},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await ctx.db.commit()
    await ctx.db.refresh(record)
    return record


@router.get("/{record_id}/download")
@limiter.limit("100/minute")
async def download_pdf(
    request: Request,
    record_id: uuid.UUID,
    ctx: TenantContext,
    current_user: DoctorOrAbove,
    inline: bool = Query(True, description="True para ver en navegador, False para descargar"),
):
    record = await _fetch_and_authorize(record_id, ctx, current_user)
    _hide_voided_from_non_owner(record, current_user)

    if not record.s3_pdf_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este expediente no tiene archivo adjunto.",
        )

    key = record.s3_pdf_key
    filename = f"expediente_{record_id}.pdf"

    await log_audit(
        ctx.db,
        event_type=EventType.RECORD_PDF_DOWNLOADED,
        entity_type="MedicalRecord",
        clinic_id=ctx.clinic_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        entity_id=record_id,
        source=request.url.path,
        data={"actor_role": current_user.role},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        commit=True,
    )

    # Archivo guardado en la base (cifrado): se entrega directo, nunca por enlace público.
    if file_store.is_db_key(key):
        data, ctype = await file_store.load(ctx, record)
        name = f"expediente_{record_id}.{file_store.extension_for(ctype)}"
        disposition = "inline" if inline else "attachment"
        return Response(
            content=data,
            media_type=ctype,
            headers={
                "Content-Disposition": f'{disposition}; filename="{name}"',
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    # Backward compat: records uploaded before S3 migration have a local path.
    # Run scripts/migrate_pdfs_to_s3.py to convert these and remove this branch.
    if key.startswith("uploads/"):
        base = Path("uploads").resolve()
        file_path = Path(key).resolve()
        if not str(file_path).startswith(str(base) + "/"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso no permitido.")
        if not file_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No se encontró el archivo.",
            )
        disposition = "inline" if inline else "attachment"
        return FileResponse(
            path=str(file_path),
            media_type="application/pdf",
            headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
        )

    url = await s3.presigned_download_url(key, filename=filename, inline=inline)
    return {"url": url, "expires_in": settings.S3_PRESIGNED_URL_TTL}
