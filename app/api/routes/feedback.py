"""
app/api/routes/feedback.py
──────────────────────────────────────────────────────────────────────────────
"Reportar falla o idea": cualquier usuario del staff crea reportes y ve los
suyos. La clínica y el usuario salen del JWT; el navegador, del User-Agent.
El superadmin los administra en app/api/routes/admin.py.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.api.deps import AnyStaff, CurrentUser, TenantContext
from app.core.limiter import limiter
from app.models.feedback_report import FeedbackReport, FeedbackStatus

router = APIRouter(prefix="/feedback", tags=["Feedback"])


class FeedbackCreate(BaseModel):
    kind: Literal["bug", "idea"]
    body: str = Field(..., min_length=5, max_length=2000)
    screen: Optional[str] = Field(None, max_length=80)

    @field_validator("body")
    @classmethod
    def _strip_body(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 5:
            raise ValueError("Escribe al menos 5 caracteres.")
        return v


class FeedbackMine(BaseModel):
    id: uuid.UUID
    kind: str
    body: str
    screen: Optional[str]
    status: str
    created_at: datetime


# body_enc es EncryptedString: se cifra al guardar y llega ya descifrado al leer
# (una sola capa, igual que AppointmentNote.content_enc).


@router.post("", response_model=FeedbackMine, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/hour")
async def create_feedback(
    request: Request,
    body: FeedbackCreate,
    ctx: TenantContext,
    current_user: CurrentUser,
    _: AnyStaff,
):
    report = FeedbackReport(
        clinic_id=ctx.clinic_id,
        user_id=current_user.id,
        kind=body.kind,
        body_enc=body.body,
        screen=(body.screen or "").strip()[:80] or None,
        user_agent=(request.headers.get("user-agent") or "")[:300] or None,
        status=FeedbackStatus.NEW,
    )
    ctx.db.add(report)
    await ctx.db.commit()
    await ctx.db.refresh(report)
    return FeedbackMine(
        id=report.id, kind=report.kind, body=body.body, screen=report.screen,
        status=report.status, created_at=report.created_at,
    )


@router.get("/mine", response_model=List[FeedbackMine])
@limiter.limit("60/minute")
async def list_my_feedback(
    request: Request,
    ctx: TenantContext,
    current_user: CurrentUser,
    _: AnyStaff,
):
    rows = (await ctx.db.execute(
        select(FeedbackReport)
        .where(
            FeedbackReport.clinic_id == ctx.clinic_id,
            FeedbackReport.user_id == current_user.id,
        )
        .order_by(FeedbackReport.created_at.desc())
        .limit(100)
    )).scalars().all()
    return [
        FeedbackMine(
            id=r.id, kind=r.kind, body=r.body_enc, screen=r.screen,
            status=r.status, created_at=r.created_at,
        )
        for r in rows
    ]
