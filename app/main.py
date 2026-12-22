from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
import hashlib
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.api.routes import (
    auth_router,
    patients_router,
    doctors_router,
    appointments_router,
    medical_records_router,
    analytics_router,
    locations_router,
    users_router,
    health_router,
    internal_router,
    public_page_router,
    booking_router,
    verify_router,
    clinics_router,
    billing_router,
    webhooks_router,
    reschedule_requests_router,
    feedback_router,
    admin_router,
)
from app.core.limiter import limiter
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.db.session import engine
from app.models.base import Base

_ROOT = Path(__file__).resolve().parent.parent

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.1.0",
    description="Backend para Med-Sync: Gestión Dental SaaS",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

# index.html carga FullCalendar y Chart.js desde cdn.jsdelivr.net; no usa
# ningún otro CDN ni <img> remota. Usa <script>/<style> inline y atributos
# onclick="…"/style="…" en todo el archivo (es un solo HTML+JS vanilla),
# por eso script-src/style-src necesitan 'unsafe-inline' por ahora — mejora
# pendiente: mover a nonces o hashes. font-src necesita data: porque el CSS
# de FullCalendar empaqueta su fuente de iconos como data: URI inline.
# img-src blob: y worker-src 'self' existen solo por el visor de archivos de
# Expedientes (fotos ya descifradas en memoria y el worker de PDF.js). Ver CLAUDE.md.
_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: blob:; "    # blob: solo para el visor de archivos de Expedientes
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self'; "             # worker de PDF.js (static/vendor/pdfjs), solo el visor de PDF
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = _CSP
    return response


app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── Public routes (no JWT required) ─────────────────────────────────────────
# GET /health, /health/db
app.include_router(health_router)
# HTML pages (no prefix)
app.include_router(public_page_router)
# /api/v1/public/book/*
app.include_router(booking_router, prefix="/api/v1")
# /api/v1/public/verify/*
app.include_router(verify_router, prefix="/api/v1")

# ── Authenticated routes ─────────────────────────────────────────────────────
app.include_router(auth_router, prefix="/api/v1")
app.include_router(patients_router, prefix="/api/v1")
app.include_router(doctors_router, prefix="/api/v1")
app.include_router(appointments_router, prefix="/api/v1")
app.include_router(medical_records_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(locations_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(clinics_router, prefix="/api/v1")
app.include_router(billing_router, prefix="/api/v1")
app.include_router(webhooks_router, prefix="/api/v1")
app.include_router(reschedule_requests_router, prefix="/api/v1")
app.include_router(feedback_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")


# Versión publicada: Render pone el commit en RENDER_GIT_COMMIT. La página la lleva
# en <meta name="app-version"> y la compara con GET /version al volver a la pestaña;
# si cambió, avisa "Hay una versión nueva" (una pestaña abierta no se recarga sola).
APP_VERSION = (settings.RENDER_GIT_COMMIT or "dev")[:12]

# no-cache: el navegador siempre pregunta antes de reusar la página; si no cambió,
# recibe un 304 (barato). Sin esto podía quedarse con una versión vieja un rato.
_PAGE_CACHE: dict = {}


def _page(name: str, request: Request) -> Response:
    path = _ROOT / name
    mtime = path.stat().st_mtime
    cached = _PAGE_CACHE.get(name)
    if cached is None or cached[0] != mtime:
        html = path.read_bytes().replace(
            b"<head>",
            b'<head>\n  <meta name="app-version" content="' + APP_VERSION.encode() + b'" />',
            1,
        )
        etag = '"' + hashlib.sha256(html).hexdigest()[:32] + '"'
        cached = (mtime, html, etag)
        _PAGE_CACHE[name] = cached
    _, html, etag = cached
    headers = {"Cache-Control": "no-cache", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=html, media_type="text/html; charset=utf-8", headers=headers)


@app.get("/", include_in_schema=False)
@app.get("/app", include_in_schema=False)
async def frontend(request: Request):
    return _page("index.html", request)


@app.get("/version", include_in_schema=False)
async def version():
    return Response(
        content='{"version": "' + APP_VERSION + '"}',
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


# Ícono y manifest para "Agregar a pantalla de inicio" (iPhone y Android).
app.mount("/static", StaticFiles(directory=_ROOT / "static"), name="static")


@app.get("/manifest.webmanifest", include_in_schema=False)
async def web_manifest():
    return FileResponse(_ROOT / "manifest.webmanifest", media_type="application/manifest+json")


# Panel del superadmin. La página es estática y no trae datos: todo sale de
# /api/v1/admin/*, que responde 404 a quien no sea superadmin.
@app.get("/admin", include_in_schema=False)
async def admin_page(request: Request):
    return _page("admin.html", request)


@app.on_event("startup")
async def startup_event():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ Tablas creadas/verificadas en startup")


app.include_router(internal_router)
