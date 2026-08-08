"""
Endpoint de lectura de motivos de cancelación (03_DATABASE.md §7). Catálogo
global de referencia — cualquier usuario autenticado puede leerlo, sin
permiso específico (no hay pantalla ni matriz de permisos dedicada, ver
domain/cancellation_reasons/models.py).
"""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cancellation_reasons.use_cases import list_cancellation_reasons
from gastroerp.core.security import get_current_auth_context
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/cancellation-reasons", tags=["cancellation-reasons"])


class CancellationReasonResponse(BaseModel):
    id: uuid.UUID
    codigo: str
    nombre: str

    @classmethod
    def from_model(cls, reason: CancellationReason) -> "CancellationReasonResponse":
        return cls(id=reason.id, codigo=reason.codigo, nombre=reason.nombre)


@router.get("", response_model=list[CancellationReasonResponse])
async def list_reasons(
    _auth: AuthContext = Depends(get_current_auth_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[CancellationReasonResponse]:
    reasons = await list_cancellation_reasons(session)
    return [CancellationReasonResponse.from_model(r) for r in reasons]
