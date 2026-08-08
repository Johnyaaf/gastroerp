"""
Lectura del catálogo de motivos de cancelación (03_DATABASE.md §7). Solo
lectura en este incremento — ver nota de alcance en
domain/cancellation_reasons/models.py.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.cancellation_reasons.models import CancellationReason


async def list_cancellation_reasons(session: AsyncSession) -> list[CancellationReason]:
    stmt = select(CancellationReason).where(CancellationReason.activo.is_(True))
    return list((await session.execute(stmt)).scalars().all())
