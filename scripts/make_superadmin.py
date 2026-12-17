"""
scripts/make_superadmin.py
──────────────────────────────────────────────────────────────────────────────
Pone (o quita) la marca users.is_superadmin. Es la ÚNICA forma de ponerla:
ningún endpoint ni el registro la aceptan.

Para entrar al panel /admin hacen falta las dos cosas:
  1. esta marca, y
  2. el correo en la variable SUPERADMIN_EMAILS (en Render).

Uso en local contra dev (lee .env.dev):
    python -m scripts.make_superadmin tu@correo.com

Uso contra prod desde tu equipo (el plan gratis de Render no tiene Shell):
    python -m scripts.make_superadmin tu@correo.com --env-file secrets/render-prod.env

  El archivo debe traer, copiadas de Render, DATABASE_URL, ENCRYPTION_KEYS y
  SEARCH_HMAC_KEY (SUPERADMIN_EMAILS es opcional, solo para el aviso). Si falta
  alguna, el script se detiene antes de conectarse: no rellena con .env.dev.

Otras opciones:
    --revoke              quita la marca
    --clinic-id <uuid>    si el correo existe en varias clínicas
    --retries N           intentos ante timeout de red (default 5)

Es seguro repetirlo: si el usuario ya tiene el valor pedido no escribe nada.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

_REQUIRED_IN_ENV_FILE = ("DATABASE_URL", "ENCRYPTION_KEYS", "SEARCH_HMAC_KEY")


def _load_env_file(path: str) -> set[str]:
    """Carga KEY=VALUE del archivo en os.environ (antes de importar app.*).

    Las variables de entorno tienen prioridad sobre .env.dev en
    pydantic-settings, así que basta con exigir que las claves críticas
    vengan en el archivo para no mezclar valores de dev con prod.
    Nunca imprime valores.
    """
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"No existe el archivo {path}.")
    loaded: set[str] = set()
    for raw in p.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if value:
            os.environ[key] = value
            loaded.add(key)
    missing = [k for k in _REQUIRED_IN_ENV_FILE if k not in loaded]
    if missing:
        raise SystemExit(
            f"Faltan en {path}: {', '.join(missing)}. Cópialas de Render; "
            "no se usan las de .env.dev para no mezclar dev con prod."
        )
    return loaded


def _is_transient(exc: BaseException) -> bool:
    """Errores de red / conexión que vale la pena reintentar."""
    from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError

    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True
    if isinstance(exc, (OperationalError, InterfaceError)):
        return True
    if isinstance(exc, DBAPIError) and exc.connection_invalidated:
        return True
    cause = exc.__cause__ or exc.__context__
    return cause is not None and cause is not exc and _is_transient(cause)


async def _apply_once(email: str, clinic_id: str | None, revoke: bool, check_list: bool) -> None:
    from app.core.config import settings
    from app.core.crypto import CryptoError, decrypt
    from app.db.session import AsyncSessionLocal
    from app.models.audit_log import EventType
    from app.services.audit import log_audit
    from scripts.reset_password import _resolve_user

    target = not revoke
    async with AsyncSessionLocal() as db:
        user = await _resolve_user(db, email, clinic_id)

        # Comprobar que ENCRYPTION_KEYS es la correcta antes de escribir nada:
        # el correo guardado debe descifrar al mismo correo que se pidió.
        # (El registro lo cifra dos veces; si viniera cifrado una sola vez,
        # la columna ya lo entrega en claro.)
        try:
            stored = decrypt(user.email_enc)
        except CryptoError:
            stored = user.email_enc
        if (stored or "").strip().lower() != email.strip().lower():
            raise SystemExit(
                "El correo guardado no se pudo descifrar con ENCRYPTION_KEYS. "
                "Revisa que la clave sea la misma que en Render. No se cambió nada."
            )

        before = bool(user.is_superadmin)
        if before == target:
            print(f"Sin cambios: {email} ya tenía is_superadmin = {target} (clínica {user.clinic_id}).")
        else:
            user.is_superadmin = target
            await log_audit(
                db,
                event_type=EventType.ADMIN_SUPERADMIN_GRANTED if target else EventType.ADMIN_SUPERADMIN_REVOKED,
                entity_type="User",
                clinic_id=user.clinic_id,
                entity_id=user.id,
                source="scripts/make_superadmin.py",
                data={"before": {"is_superadmin": before}, "after": {"is_superadmin": target}},
            )
            await db.commit()
            print(f"OK: is_superadmin = {target} para {email} (clínica {user.clinic_id}).")

    if target and check_list and email.strip().lower() not in settings.superadmin_emails:
        print("Aviso: ese correo NO está en SUPERADMIN_EMAILS; todavía no podrá entrar a /admin.")


async def main(email: str, clinic_id: str | None, revoke: bool, retries: int, check_list: bool) -> None:
    from app.db.session import engine

    try:
        for attempt in range(1, retries + 1):
            try:
                await _apply_once(email, clinic_id, revoke, check_list)
                return
            except Exception as exc:  # noqa: BLE001 — se filtra abajo
                from app.core.crypto import CryptoError

                if isinstance(exc, CryptoError) or isinstance(exc.__cause__, CryptoError):
                    raise SystemExit(
                        "No se pudieron descifrar los datos con ENCRYPTION_KEYS. "
                        "Revisa que la clave sea la misma que en Render. No se cambió nada."
                    )
                if not _is_transient(exc) or attempt == retries:
                    if _is_transient(exc):
                        raise SystemExit(
                            f"No se pudo conectar a la base después de {retries} intentos "
                            f"({type(exc).__name__}). No se cambió nada; vuelve a intentarlo."
                        )
                    raise
                wait = min(2 ** attempt, 20)
                print(f"Intento {attempt}/{retries} falló por la red ({type(exc).__name__}); reintento en {wait}s…")
                await engine.dispose()
                await asyncio.sleep(wait)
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
    parser.add_argument("--env-file", default=None,
                        help="Archivo con DATABASE_URL, ENCRYPTION_KEYS y SEARCH_HMAC_KEY (p. ej. secrets/render-prod.env).")
    parser.add_argument("--retries", type=int, default=5, help="Intentos ante timeout de red (default 5).")
    args = parser.parse_args()

    check_list = True
    if args.env_file:
        loaded = _load_env_file(args.env_file)
        # Sin SUPERADMIN_EMAILS en el archivo se leería el de .env.dev: mejor no avisar nada.
        check_list = "SUPERADMIN_EMAILS" in loaded
        print(f"Usando {args.env_file} ({len(loaded)} variables).")

    asyncio.run(main(args.email, args.clinic_id, args.revoke, max(1, args.retries), check_list))
