"""
app/services/clinic_admin.py
──────────────────────────────────────────────────────────────────────────────
Reglas de prueba/plan/suspensión de una clínica. Las usan el panel /admin
(app/api/routes/admin.py) y scripts/manage_trial.py, para que ambos hagan
exactamente lo mismo. No hacen commit: eso le toca al que llama.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.models.clinic import Clinic, PlanTier, SubscriptionStatus


def snapshot(clinic: Clinic) -> dict[str, Any]:
    """Campos no sensibles para before/after del audit log."""
    return {
        "status": str(clinic.subscription_status),
        "plan": str(clinic.plan_tier),
        "trial_ends_at": clinic.trial_ends_at.isoformat() if clinic.trial_ends_at else None,
    }


def start_trial(clinic: Clinic, days: int) -> None:
    clinic.subscription_status = SubscriptionStatus.TRIALING
    clinic.trial_ends_at = datetime.now(timezone.utc) + timedelta(days=days)
    clinic.past_due_since = None


def extend_trial(clinic: Clinic, days: int) -> None:
    """Suma días desde el fin de la prueba si sigue vigente, o desde ahora si ya venció."""
    now = datetime.now(timezone.utc)
    base = clinic.trial_ends_at if (clinic.trial_ends_at and clinic.trial_ends_at > now) else now
    clinic.trial_ends_at = base + timedelta(days=days)
    if clinic.subscription_status != SubscriptionStatus.TRIALING:
        clinic.subscription_status = SubscriptionStatus.TRIALING


def activate(clinic: Clinic, plan: Optional[str] = None) -> None:
    clinic.subscription_status = SubscriptionStatus.ACTIVE
    clinic.trial_ends_at = None
    clinic.past_due_since = None
    if plan:
        clinic.plan_tier = PlanTier(plan)


def suspend(clinic: Clinic) -> None:
    clinic.subscription_status = SubscriptionStatus.SUSPENDED
