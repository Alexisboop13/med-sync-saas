"""
app/services/scheduling.py
──────────────────────────────────────────────────────────────────────────────
Shared doctor-schedule helpers.

Used by both the public self-booking flow (app/api/routes/booking.py) and the
staff-facing appointments API (app/api/routes/appointments.py) so working-hours
validation stays identical regardless of who is creating/moving the
appointment.

Zona horaria
────────────
Las citas se guardan siempre en UTC, pero `doctor.working_hours` y los días
("hoy", "21/12") están en la hora local de la clínica (`clinic.timezone`,
default America/Mexico_City). Toda comparación contra el horario o todo corte
por día debe convertir primero a esa zona con los helpers de este módulo.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Iterator, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.doctor_time_off import DoctorTimeOff

DAY_ABBR = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_DAY_NAMES_PLURAL_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"]

DEFAULT_TIMEZONE = "America/Mexico_City"


# ── Zona horaria de la clínica ────────────────────────────────────────────────

def clinic_zone(tz_name: Optional[str]) -> ZoneInfo:
    """ZoneInfo de la clínica; cae a America/Mexico_City si falta o es inválida."""
    try:
        return ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TIMEZONE)


async def get_clinic_zone(db: AsyncSession, clinic_id: uuid.UUID) -> ZoneInfo:
    tz_name = (
        await db.execute(select(Clinic.timezone).where(Clinic.id == clinic_id))
    ).scalar_one_or_none()
    return clinic_zone(tz_name)


def to_local(dt: datetime, tz: ZoneInfo) -> datetime:
    """Convierte a la hora local de la clínica (naive se interpreta como UTC)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz)


def local_day_start(d: date, tz: ZoneInfo) -> datetime:
    """Instante UTC en que empieza el día `d` en la zona de la clínica."""
    return datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(timezone.utc)


def local_day_bounds(d: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """[inicio, fin) en UTC del día local `d`."""
    return local_day_start(d, tz), local_day_start(d + timedelta(days=1), tz)


def iter_day_slots(
    doctor: Doctor, d: date, tz: ZoneInfo, duration: timedelta
) -> Iterator[tuple[datetime, datetime]]:
    """Slots (inicio, fin) en UTC dentro del horario del doctor para el día local `d`."""
    for block in (doctor.working_hours or {}).get(DAY_ABBR[d.weekday()], []):
        try:
            bsh, bsm = map(int, block["start"].split(":"))
            beh, bem = map(int, block["end"].split(":"))
        except (KeyError, ValueError, AttributeError):
            continue
        slot_start = datetime(d.year, d.month, d.day, bsh, bsm, tzinfo=tz).astimezone(timezone.utc)
        block_end = datetime(d.year, d.month, d.day, beh, bem, tzinfo=tz).astimezone(timezone.utc)
        while slot_start + duration <= block_end:
            yield slot_start, slot_start + duration
            slot_start += duration


# ── Validación de horario ─────────────────────────────────────────────────────

def doctor_display_name(doctor: Doctor) -> str:
    """'Dr. Axel' (título + nombre). Usa `doctor.user` solo si ya está cargado
    (en async no se puede cargar perezosamente); si no hay nombre, ''."""
    user = None
    if "user" not in sa_inspect(doctor).unloaded:
        user = doctor.user
    name = getattr(user, "full_name_enc", None) if user else None
    # El nombre del usuario puede venir con una capa de cifrado de más
    # (deuda conocida del registro): se descifra mientras se pueda.
    for _ in range(2):
        if not name:
            break
        try:
            name = decrypt(name)
        except Exception:
            break
    if not name:
        return ""
    return f"{doctor.title or 'Dr.'} {name}".strip()


def _fmt_blocks(schedule: list) -> str:
    """'de 09:00 a 14:00 y de 16:00 a 19:00'."""
    parts = [
        f"de {b.get('start', '?')} a {b.get('end', '?')}"
        for b in schedule
        if isinstance(b, dict)
    ]
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " y " + parts[-1]


def _doctor_subject(doctor: Doctor) -> str:
    """'El Dr. Axel' / 'La Dra. Ana' / 'El doctor'."""
    who = doctor_display_name(doctor)
    article = "La" if (doctor.title or "").lower().startswith("dra") else "El"
    return f"{article} {who}" if who else "El doctor"


_MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
              "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fmt_day_range_es(a: date, b: date) -> str:
    """'el 24 de diciembre' / 'del 24 al 31 de diciembre' / 'del 30 de diciembre al 2 de enero'."""
    if a == b:
        return f"el {a.day} de {_MONTHS_ES[a.month - 1]}"
    if (a.year, a.month) == (b.year, b.month):
        return f"del {a.day} al {b.day} de {_MONTHS_ES[b.month - 1]}"
    return f"del {a.day} de {_MONTHS_ES[a.month - 1]} al {b.day} de {_MONTHS_ES[b.month - 1]}"


async def time_off_days(
    db: AsyncSession, clinic_id: uuid.UUID, doctor_id: uuid.UUID, start: date, end: date
) -> set[date]:
    """Días locales (start..end) en que el doctor tiene un bloqueo."""
    rows = (await db.execute(
        select(DoctorTimeOff.starts_on, DoctorTimeOff.ends_on).where(
            DoctorTimeOff.clinic_id == clinic_id,
            DoctorTimeOff.doctor_id == doctor_id,
            DoctorTimeOff.starts_on <= end,
            DoctorTimeOff.ends_on >= start,
        )
    )).all()
    out: set[date] = set()
    for a, b in rows:
        d = max(a, start)
        while d <= min(b, end):
            out.add(d)
            d += timedelta(days=1)
    return out


async def assert_not_time_off(
    db: AsyncSession, doctor: Doctor, starts_at: datetime, ends_at: datetime, tz: ZoneInfo
) -> None:
    """422 si la cita cae en un día bloqueado del doctor (vacaciones, etc.)."""
    first = to_local(starts_at, tz).date()
    last = to_local(ends_at - timedelta(microseconds=1), tz).date() if ends_at > starts_at else first
    row = (await db.execute(
        select(DoctorTimeOff).where(
            DoctorTimeOff.clinic_id == doctor.clinic_id,
            DoctorTimeOff.doctor_id == doctor.id,
            DoctorTimeOff.starts_on <= last,
            DoctorTimeOff.ends_on >= first,
        ).order_by(DoctorTimeOff.starts_on).limit(1)
    )).scalar_one_or_none()
    if row is None:
        return
    reason = (row.reason_enc or "").strip()
    why = f" ({reason[0].lower() + reason[1:]})" if reason else ""
    raise HTTPException(
        status_code=422,
        detail=(
            f"{_doctor_subject(doctor)} no atiende {fmt_day_range_es(row.starts_on, row.ends_on)}{why}. "
            "Por favor selecciona otro día."
        ),
    )


def validate_working_hours(
    doctor: Doctor, starts_at: datetime, ends_at: datetime, tz: ZoneInfo
) -> None:
    """Raise 422 if the requested slot falls outside the doctor's working_hours.

    `starts_at`/`ends_at` llegan en UTC; el horario del doctor está en la hora
    local de la clínica (`tz`), así que se comparan ya convertidos.
    """
    local_start = to_local(starts_at, tz)
    working_hours = doctor.working_hours or {}
    day_key = DAY_ABBR[local_start.weekday()]
    schedule = working_hours.get(day_key, [])

    subject = _doctor_subject(doctor)
    if not schedule:
        raise HTTPException(
            status_code=422,
            detail=(
                f"{subject} no atiende los {_DAY_NAMES_PLURAL_ES[local_start.weekday()]}. "
                "Por favor selecciona otro día."
            ),
        )

    slot_start_minutes = local_start.hour * 60 + local_start.minute
    # Duración real (no la hora de fin) para que una cita que cruza medianoche
    # no "quepa" por accidente.
    slot_end_minutes = slot_start_minutes + int((ends_at - starts_at).total_seconds() // 60)

    for block in schedule:
        try:
            bsh, bsm = map(int, block["start"].split(":"))
            beh, bem = map(int, block["end"].split(":"))
            block_start = bsh * 60 + bsm
            block_end = beh * 60 + bem
            if block_start <= slot_start_minutes and slot_end_minutes <= block_end:
                return
        except (KeyError, ValueError):
            continue

    raise HTTPException(
        status_code=422,
        detail=f"{subject} atiende ese día {_fmt_blocks(schedule)}.",
    )
