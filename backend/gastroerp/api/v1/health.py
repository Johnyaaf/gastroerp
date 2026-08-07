"""
Endpoint de salud. Primer endpoint del sistema, deliberadamente simple:
sirve para validar Fase 1 (arquitectura ejecutable) antes de construir
cualquier lógica de negocio del Módulo 01.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    """Confirma que la API está viva, sin tocar la base de datos."""
    return {"status": "ok", "service": "gastroerp-api"}


@router.get("/health/db")
async def health_check_db(session: AsyncSession = Depends(get_db_session)) -> dict:
    """Confirma que la API puede conectarse y consultar PostgreSQL."""
    result = await session.execute(text("SELECT 1"))
    result.scalar_one()
    return {"status": "ok", "database": "connected"}
