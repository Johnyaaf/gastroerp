"""
Configuración de la conexión a PostgreSQL vía SQLAlchemy async.

Nota de arquitectura (02_ARCHITECTURE.md §1.1): el modelo de datos usa un
esquema compartido con tenant_id en cada tabla de negocio. Este módulo NO
implementa todavía el filtrado por tenant a nivel de sesión (RLS o
`SET app.tenant_id`) — eso se agrega cuando exista un segundo tenant real,
según quedó documentado como deuda técnica explícita. Por ahora, el
filtrado por tenant_id se hace explícito en cada query de application/.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from gastroerp.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    echo=settings.environment == "development",
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Clase base declarativa para todos los modelos ORM del sistema."""

    pass


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependencia de FastAPI que entrega una sesión por request y garantiza
    su cierre. Los casos de uso en application/ reciben la sesión ya abierta,
    nunca crean una propia.
    """
    async with AsyncSessionLocal() as session:
        yield session
