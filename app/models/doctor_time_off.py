"""
DoctorTimeOff — días sueltos en que un doctor no atiende (vacaciones,
congreso, día festivo). No toca su horario semanal (`Doctor.working_hours`):
la validación de citas y los horarios libres lo restan aparte.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.types import NullableEncryptedString
from app.models.base import TenantBase

if TYPE_CHECKING:
    from app.models.doctor import Doctor


class DoctorTimeOff(TenantBase):
    __tablename__ = "doctor_time_off"

    doctor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Días locales de la clínica, inclusivos: del 24 al 31 = 24..31.
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    # "Vacaciones", "Congreso"... Va cifrado: puede ser algo personal.
    reason_enc: Mapped[Optional[str]] = mapped_column(NullableEncryptedString, nullable=True)

    doctor: Mapped["Doctor"] = relationship(
        "Doctor",
        back_populates="time_off",
        lazy="select",
    )

    __table_args__ = (
        Index("ix_doctor_time_off_doctor_dates", "clinic_id", "doctor_id", "starts_on", "ends_on"),
        CheckConstraint("ends_on >= starts_on", name="ck_doctor_time_off_range"),
    )

    def __repr__(self) -> str:
        return f"<DoctorTimeOff doctor={self.doctor_id} {self.starts_on}..{self.ends_on}>"
