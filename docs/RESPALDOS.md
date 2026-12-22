# Respaldos de prod

Workflow: `.github/workflows/respaldo-prod.yml` ("Respaldo de prod" en la pestaña Actions).

- Corre cada noche a las 03:00 (CDMX). También se puede correr a mano con **Run workflow**.
- Hace `pg_dump` 18 de Neon medsync-prod y lo restaura en un Postgres 18 desechable para comprobar que sirve.
- Después lo cifra con gpg (AES-256) y lo guarda como artifact **30 días**.
- El repo es público, así que cualquiera con cuenta de GitHub puede descargar los artifacts. Por eso solo se sube el archivo cifrado. Sin la frase de `BACKUP_PASSPHRASE` no sirve.
- Si algo falla, la corrida queda en rojo y GitHub te manda un correo.
- Si el repo pasa 60 días sin actividad, GitHub apaga los workflows programados. Para volver a encenderlo: Actions → "Respaldo de prod" → **Enable workflow**.

## Secrets

En Settings → Secrets and variables → Actions:

| Secret | Valor |
|---|---|
| `PROD_DATABASE_URL` | La cadena de conexión de Neon medsync-prod. Sirve la forma `postgresql://…`; el workflow cambia solo la forma `+asyncpg` y el `-pooler`. |
| `BACKUP_PASSPHRASE` | Una frase larga (20 caracteres o más). **Guárdala también fuera de GitHub**: sin ella, los respaldos no se pueden abrir. |

## Descargar un respaldo

1. En GitHub, ve a Actions → "Respaldo de prod" y abre una corrida en verde.
2. Abajo, en **Artifacts**, descarga `medsync-prod-AAAA-MM-DD_HHMMZ`. Baja un `.zip`.
3. Descomprímelo. Trae `….dump.gpg` y `….dump.gpg.sha256`.

## Restaurarlo en dev para comprobarlo

Se necesitan `pg_restore` y `psql` **18**. El Postgres 17 instalado no lee respaldos hechos con la versión 18. Se instalan gratis con:

```powershell
winget install PostgreSQL.PostgreSQL.18
```

Después, en Git Bash, dentro de la carpeta descomprimida:

```bash
sha256sum -c medsync-prod-*.dump.gpg.sha256          # debe decir OK
gpg --output medsync.dump --decrypt medsync-prod-*.dump.gpg   # pide la frase
```

Para restaurar en dev (**borra lo que haya en dev**), copia la cadena de conexión **directa** de medsync-dev desde la consola de Neon. No pegues la cadena en el chat ni la guardes en el repo.

```bash
PG18="/c/Program Files/PostgreSQL/18/bin"
read -rs -p "URL de dev: " DEVURL; echo
"$PG18/pg_restore" --clean --if-exists --no-owner --no-privileges -d "$DEVURL" medsync.dump
"$PG18/psql" "$DEVURL" -Atc "select version_num from alembic_version; select count(*) from patients; select count(*) from medical_records;"
```

Los conteos deben coincidir con el resumen de esa corrida en GitHub. Al terminar, borra `medsync.dump` y limpia dev.

Los datos de pacientes están cifrados con las llaves de prod. En dev, la app no puede leerlos; para eso harían falta las llaves de prod, y esas no salen de Render.
