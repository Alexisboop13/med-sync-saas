"""
scripts/make_superadmin.py
──────────────────────────────────────────────────────────────────────────────
Pone (o quita) la marca users.is_superadmin. Es la ÚNICA forma de ponerla:
ningún endpoint ni el registro la aceptan. Se corre desde el servidor
(Shell de Render) o en local contra dev.

Para entrar al panel /admin hacen falta las dos cosas:
  1. esta marca, y
  2. el correo en la variable SUPERADMIN_EMAILS.

Uso:
    python -m scripts.make_superadmin tu@correo.com
    python -m scripts.make_superadmin tu@correo.com --revoke
    python -m scripts.make_superadmin tu@correo.com --clinic-id <uuid>   # si el correo existe en varias clínicas
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.config import settings
from app.db.session import AsyncSessionLocal, engine
from app.models.audit_log import EventType
from app.services.audit import log_audit
from scripts.reset_password import _resolve_user


async def main(email: str, clinic_id: str | None, revoke: bool) -> None:
    try:
        async with AsyncSessionLocal() as db:
            user = await _resolve_user(db, email, clinic_id)
            before = bool(user.is_superadmin)
            user.is_superadmin = not revoke
            await log_audit(
                db,
                event_type=EventType.ADMIN_SUPERADMIN_REVOKED if revoke else EventType.ADMIN_SUPERADMIN_GRANTED,
                entity_type="User",
                clinic_id=user.clinic_id,
                entity_id=user.id,
                source="scripts/make_superadmin.py",
                data={"before": {"is_superadmin": before}, "after": {"is_superadmin": not revoke}},
            )
            await db.commit()

            print(f"OK: is_superadmin = {not revoke} para {email} (clínica {user.clinic_id}).")
            if not revoke and email.strip().lower() not in settings.superadmin_emails:
                print("Aviso: ese correo NO está en SUPERADMIN_EMAILS; todavía no podrá entrar a /admin.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="python -m scripts.make_superadmin",
        description="Pone o quita la marca de superadmin de un usuario.",
    )
    parser.add_argument("email")
    parser.add_argument("--clinic-id", default=None, help="UUID de clínica (solo si el correo existe en varias).")
    parser.add_argument("--revoke", action="store_true", help="Quita la marca en vez de ponerla.")
    args = parser.parse_args()
    asyncio.run(main(args.email, args.clinic_id, args.revoke))
