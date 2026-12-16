from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    echo=False,
    # Verifica la conexión antes de usarla: Neon cierra conexiones inactivas
    # (y suspende la compute), y sin esto la primera consulta tras un rato
    # sin uso fallaba con una conexión muerta del pool.
    pool_pre_ping=True,
    connect_args={
        "server_settings": {"search_path": "public"},
        # Segundos máximos para establecer la conexión (asyncpg; default 60).
        "timeout": 10,
    },
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
