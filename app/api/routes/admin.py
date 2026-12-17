"""
app/api/routes/admin.py
──────────────────────────────────────────────────────────────────────────────
Panel del superadmin del producto (/admin). Todo detrás de `SuperAdmin`
(users.is_superadmin + correo en SUPERADMIN_EMAILS; si no, 404).

ÚNICA excepción documentada a "clinic_id en cada query" (ver CLAUDE.md):
estas rutas cruzan clínicas a propósito, pero solo devuelven TOTALES y datos
de la clínica (nombre, estado). Nunca leen pacientes, expedientes, notas ni
campos _enc, salvo el texto de los reportes de fallas/ideas y el nombre
del usuario del staff que los envió.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text

from app.api.deps import DBSession, SuperAdmin
from app.core.config import settings
from app.core.crypto import decrypt
from app.core.limiter import limiter
from app.models.appointment import Appointment
from app.models.audit_log import AuditLog, EventType
from app.models.clinic import Clinic, PlanTier, SubscriptionStatus
from app.models.feedback_report import FeedbackReport
from app.models.medical_record_file import MedicalRecordFile
from app.models.user import User
from app.services import clinic_admin
from app.services.audit import log_audit

router = APIRouter(prefix="/admin", tags=["Admin"], include_in_schema=False)


# ── Schemas ───────────────────────────────────────────────────────────────────

class AdminClinicRow(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    status: str               # trial | trial_expired | active | past_due | suspended | canceled
    subscription_status: str
    plan: str
    trial_days_remaining: Optional[int]
    trial_ends_at: Optional[datetime]
    users: int
    appts_last_7d: int
    last_login_at: Optional[datetime]
    created_at: datetime


class AdminStorage(BaseModel):
    """Solo totales: nunca archivos, nombres ni datos de pacientes."""
    db_bytes: int              # tamaño total de la base (pg_database_size)
    files_bytes: int           # suma del tamaño original de los archivos
    files_table_bytes: int     # lo que ocupa la tabla en disco (cifrado + índices)
    files_count: int
    limit_bytes: int           # plan gratis de Neon: 1 GB por proyecto
    used_pct: float            # db_bytes / limit_bytes


class ExtendTrialBody(BaseModel):
    days: int = Field(..., ge=1, le=365)


class ActivateBody(BaseModel):
    plan: Optional[Literal["starter", "growth", "enterprise"]] = None


class AdminFeedbackRow(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    clinic_name: str
    kind: str
    body: str
    screen: Optional[str]
    user_agent: Optional[str]
    user_name: Optional[str]
    user_role: Optional[str]
    status: str
    created_at: datetime


class FeedbackStatusPatch(BaseModel):
    status: Literal["new", "in_review", "resolved"]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _status_label(c: Clinic) -> str:
    s = c.subscription_status
    if s == SubscriptionStatus.TRIALING:
        return "trial_expired" if c.is_suspended else "trial"
    if s == SubscriptionStatus.ACTIVE:
        return "active"
    if s == SubscriptionStatus.PAST_DUE:
        return "past_due"
    if s == SubscriptionStatus.CANCELED:
        return "canceled"
    return "suspended"


async def _clinic_rows(db, clinic_ids: Optional[list[uuid.UUID]] = None) -> list[AdminClinicRow]:
    since = datetime.now(timezone.utc) - timedelta(days=7)

    q = select(Clinic).order_by(Clinic.created_at.desc())
    if clinic_ids:
        q = q.where(Clinic.id.in_(clinic_ids))
    clinics = (await db.execute(q)).scalars().all()

    users = dict((await db.execute(
        select(User.clinic_id, func.count(User.id))
        .where(User.is_active.is_(True))
        .group_by(User.clinic_id)
    )).all())
    appts = dict((await db.execute(
        select(Appointment.clinic_id, func.count(Appointment.id))
        .where(Appointment.created_at >= since)
        .group_by(Appointment.clinic_id)
    )).all())
    logins = dict((await db.execute(
        select(AuditLog.clinic_id, func.max(AuditLog.occurred_at))
        .where(AuditLog.event_type == EventType.USER_LOGIN)
        .group_by(AuditLog.clinic_id)
    )).all())

    return [
        AdminClinicRow(
            id=c.id, name=c.name, slug=c.slug,
            status=_status_label(c),
            subscription_status=str(c.subscription_status),
            plan=str(c.plan_tier),
            trial_days_remaining=c.trial_days_remaining,
            trial_ends_at=c.trial_ends_at,
            users=users.get(c.id, 0),
            appts_last_7d=appts.get(c.id, 0),
            last_login_at=logins.get(c.id),
            created_at=c.created_at,
        )
        for c in clinics
    ]


async def _get_clinic_or_404(db, clinic_id: uuid.UUID) -> Clinic:
    clinic = (await db.execute(select(Clinic).where(Clinic.id == clinic_id))).scalar_one_or_none()
    if clinic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clínica no encontrada.")
    return clinic


async def _apply(request: Request, db, admin, clinic_id: uuid.UUID, event_type: str, action) -> AdminClinicRow:
    clinic = await _get_clinic_or_404(db, clinic_id)
    before = clinic_admin.snapshot(clinic)
    action(clinic)
    after = clinic_admin.snapshot(clinic)
    await log_audit(
        db,
        event_type=event_type,
        entity_type="Clinic",
        clinic_id=clinic.id,
        actor_id=admin.id,
        actor_role="superadmin",
        entity_id=clinic.id,
        source=str(request.url.path),
        data={"actor_role": "superadmin", "before": before, "after": after},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    return (await _clinic_rows(db, [clinic.id]))[0]


# ── Clínicas ──────────────────────────────────────────────────────────────────

@router.get("/clinics", response_model=List[AdminClinicRow])
@limiter.limit("60/minute")
async def list_clinics(request: Request, db: DBSession, _: SuperAdmin):
    return await _clinic_rows(db)


@router.post("/clinics/{clinic_id}/activate", response_model=AdminClinicRow)
@limiter.limit("60/minute")
async def activate_clinic(
    request: Request, clinic_id: uuid.UUID, db: DBSession, admin: SuperAdmin,
    body: Optional[ActivateBody] = None,
):
    plan = body.plan if body else None
    return await _apply(request, db, admin, clinic_id, EventType.ADMIN_CLINIC_ACTIVATED,
                        lambda c: clinic_admin.activate(c, PlanTier(plan) if plan else None))


@router.post("/clinics/{clinic_id}/extend-trial", response_model=AdminClinicRow)
@limiter.limit("60/minute")
async def extend_clinic_trial(
    request: Request, clinic_id: uuid.UUID, body: ExtendTrialBody, db: DBSession, admin: SuperAdmin,
):
    return await _apply(request, db, admin, clinic_id, EventType.ADMIN_CLINIC_TRIAL_EXTENDED,
                        lambda c: clinic_admin.extend_trial(c, body.days))


@router.post("/clinics/{clinic_id}/suspend", response_model=AdminClinicRow)
@limiter.limit("60/minute")
async def suspend_clinic(request: Request, clinic_id: uuid.UUID, db: DBSession, admin: SuperAdmin):
    return await _apply(request, db, admin, clinic_id, EventType.ADMIN_CLINIC_SUSPENDED,
                        clinic_admin.suspend)


# ── Espacio (cuándo pasar los archivos a Backblaze) ───────────────────────────

@router.get("/storage", response_model=AdminStorage)
@limiter.limit("60/minute")
async def storage_usage(request: Request, db: DBSession, _: SuperAdmin):
    db_bytes = (await db.execute(text("SELECT pg_database_size(current_database())"))).scalar_one()
    table_bytes = (
        await db.execute(text("SELECT COALESCE(pg_total_relation_size(to_regclass('medical_record_files')), 0)"))
    ).scalar_one()
    files_count, files_bytes = (
        await db.execute(select(func.count(MedicalRecordFile.id), func.coalesce(func.sum(MedicalRecordFile.size_bytes), 0)))
    ).one()
    limit_bytes = settings.DB_STORAGE_LIMIT_MB * 1024 * 1024
    return AdminStorage(
        db_bytes=int(db_bytes), files_bytes=int(files_bytes), files_table_bytes=int(table_bytes),
        files_count=int(files_count), limit_bytes=limit_bytes,
        used_pct=round(100 * int(db_bytes) / limit_bytes, 1),
    )


# ── Reportes de fallas e ideas ────────────────────────────────────────────────

def _user_field(value: Optional[str]) -> Optional[str]:
    """Campos de User (nombre): register los cifra a mano antes de que la
    columna EncryptedString los vuelva a cifrar, así que al leer queda una capa
    por quitar. Si no la hay, el valor ya es texto (mismo criterio que users.py)."""
    if not value:
        return None
    try:
        return decrypt(value)
    except Exception:
        return value


async def _feedback_rows(
    db, clinic_id: Optional[uuid.UUID] = None, fb_status: Optional[str] = None,
    report_id: Optional[uuid.UUID] = None,
) -> list[AdminFeedbackRow]:
    q = (
        select(FeedbackReport, Clinic.name, User.full_name_enc, User.role)
        .join(Clinic, Clinic.id == FeedbackReport.clinic_id)
        .outerjoin(User, (User.id == FeedbackReport.user_id) & (User.clinic_id == FeedbackReport.clinic_id))
        .order_by(FeedbackReport.created_at.desc())
        .limit(500)
    )
    if clinic_id:
        q = q.where(FeedbackReport.clinic_id == clinic_id)
    if fb_status:
        q = q.where(FeedbackReport.status == fb_status)
    if report_id:
        q = q.where(FeedbackReport.id == report_id)
    rows = (await db.execute(q)).all()
    return [
        AdminFeedbackRow(
            id=r.id, clinic_id=r.clinic_id, clinic_name=clinic_name, kind=r.kind,
            # body_enc es EncryptedString: llega ya descifrado (una sola capa).
            body=r.body_enc or "", screen=r.screen, user_agent=r.user_agent,
            user_name=_user_field(user_name_enc), user_role=user_role,
            status=r.status, created_at=r.created_at,
        )
        for r, clinic_name, user_name_enc, user_role in rows
    ]


@router.get("/feedback", response_model=List[AdminFeedbackRow])
@limiter.limit("60/minute")
async def list_feedback(
    request: Request, db: DBSession, _: SuperAdmin,
    clinic_id: Optional[uuid.UUID] = Query(None),
    fb_status: Optional[Literal["new", "in_review", "resolved"]] = Query(None, alias="status"),
):
    return await _feedback_rows(db, clinic_id, fb_status)


@router.patch("/feedback/{report_id}", response_model=AdminFeedbackRow)
@limiter.limit("60/minute")
async def update_feedback_status(
    request: Request, report_id: uuid.UUID, body: FeedbackStatusPatch, db: DBSession, admin: SuperAdmin,
):
    report = (await db.execute(
        select(FeedbackReport).where(FeedbackReport.id == report_id)
    )).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporte no encontrado.")
    before = report.status
    report.status = body.status
    await log_audit(
        db,
        event_type=EventType.ADMIN_FEEDBACK_STATUS_CHANGED,
        entity_type="FeedbackReport",
        clinic_id=report.clinic_id,
        actor_id=admin.id,
        actor_role="superadmin",
        entity_id=report.id,
        source=str(request.url.path),
        data={"actor_role": "superadmin", "before": {"status": before}, "after": {"status": body.status}},
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    return (await _feedback_rows(db, report_id=report.id))[0]
