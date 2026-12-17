"""
app/models/feedback_report.py
──────────────────────────────────────────────────────────────────────────────
FeedbackReport — "Reportar falla o idea" enviado por cualquier usuario.

- `body_enc` va cifrado: el formulario pide no escribir datos de pacientes,
  pero si alguien lo hace no queda en claro en la base.
- `screen` y `user_agent` no son PII (pestaña de la app y navegador).
- El superadmin los lee en /admin; cada usuario ve solo los suyos.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.types import EncryptedString
from app.models.base import TenantBase

if TYPE_CHECKING:
    from app.models.user import User


class FeedbackKind(StrEnum):
    BUG = "bug"
    IDEA = "idea"


class FeedbackStatus(StrEnum):
    NEW = "new"
    IN_REVIEW = "in_review"
    RESOLVED = "resolved"


class FeedbackReport(TenantBase):
    __tablename__ = "feedback_reports"

    kind: Mapped[str] = mapped_column(String(10), nullable=False)

    body_enc: Mapped[str] = mapped_column(EncryptedString, nullable=False)

    screen: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    user_agent: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=FeedbackStatus.NEW,
        server_default="new",
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    user: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="feedback_reports",
        lazy="select",
    )

    __table_args__ = (
        Index("ix_feedback_clinic_status_created", "clinic_id", "status", "created_at"),
        Index("ix_feedback_status_created", "status", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<FeedbackReport id={self.id} kind={self.kind} status={self.status}>"
