"""
Endpoints de Caja (08_MODULE_03_CAJA_SPEC.md §H). Incremento 1 del Módulo 03:
apertura/cierre de turno, movimientos manuales. Sin `payments` todavía
(Incremento 2).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cash import use_cases
from gastroerp.application.cash.dto import (
    CloseCashSessionInput,
    CreateCashMovementInput,
    OpenCashSessionInput,
)
from gastroerp.core.security import require_permission
from gastroerp.domain.cash.models import CashMovement, CashSession
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/cash-sessions", tags=["cash-sessions"])


class OpenCashSessionRequest(BaseModel):
    cash_register_id: uuid.UUID
    fondo_inicial: Decimal = Field(ge=0)


class CloseCashSessionRequest(BaseModel):
    efectivo_contado: Decimal = Field(ge=0)


class CashMovementCreateRequest(BaseModel):
    tipo: Literal["ingreso", "egreso", "retiro"]
    monto: Decimal = Field(gt=0)
    motivo: str


class CashSessionResponse(BaseModel):
    id: uuid.UUID
    cash_register_id: uuid.UUID
    usuario_apertura_id: uuid.UUID
    fondo_inicial: Decimal
    abierta_en: datetime
    cerrada_en: datetime | None
    usuario_cierre_id: uuid.UUID | None
    efectivo_esperado: Decimal | None
    efectivo_contado: Decimal | None
    diferencia: Decimal | None
    estado: str

    @classmethod
    def from_model(cls, cash_session: CashSession) -> "CashSessionResponse":
        return cls(
            id=cash_session.id,
            cash_register_id=cash_session.cash_register_id,
            usuario_apertura_id=cash_session.usuario_apertura_id,
            fondo_inicial=cash_session.fondo_inicial,
            abierta_en=cash_session.abierta_en,
            cerrada_en=cash_session.cerrada_en,
            usuario_cierre_id=cash_session.usuario_cierre_id,
            efectivo_esperado=cash_session.efectivo_esperado,
            efectivo_contado=cash_session.efectivo_contado,
            diferencia=cash_session.diferencia,
            estado=cash_session.estado,
        )


class CashMovementResponse(BaseModel):
    id: uuid.UUID
    cash_session_id: uuid.UUID
    tipo: str
    monto: Decimal
    motivo: str
    usuario_id: uuid.UUID
    created_at: datetime

    @classmethod
    def from_model(cls, movement: CashMovement) -> "CashMovementResponse":
        return cls(
            id=movement.id,
            cash_session_id=movement.cash_session_id,
            tipo=movement.tipo,
            monto=movement.monto,
            motivo=movement.motivo,
            usuario_id=movement.usuario_id,
            created_at=movement.created_at,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("", response_model=CashSessionResponse, status_code=status.HTTP_201_CREATED)
async def open_cash_session(
    payload: OpenCashSessionRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_sessions.open")),
    session: AsyncSession = Depends(get_db_session),
) -> CashSessionResponse:
    data = OpenCashSessionInput(
        cash_register_id=payload.cash_register_id, fondo_inicial=payload.fondo_inicial
    )
    cash_session = await use_cases.open_cash_session(session, auth, data, ip=_client_ip(request))
    return CashSessionResponse.from_model(cash_session)


@router.get("", response_model=Page[CashSessionResponse])
async def list_cash_sessions(
    cash_register_id: uuid.UUID | None = Query(default=None),
    location_id: uuid.UUID | None = Query(default=None),
    estado: str | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("cash_sessions.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[CashSessionResponse]:
    sessions, total = await use_cases.list_cash_sessions(
        session,
        auth,
        cash_register_id=cash_register_id,
        location_id=location_id,
        estado=estado,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page(items=[CashSessionResponse.from_model(s) for s in sessions], total=total)


@router.get("/{cash_session_id}", response_model=CashSessionResponse)
async def get_cash_session(
    cash_session_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("cash_sessions.view")),
    session: AsyncSession = Depends(get_db_session),
) -> CashSessionResponse:
    cash_session = await use_cases.get_cash_session(session, auth, cash_session_id)
    return CashSessionResponse.from_model(cash_session)


@router.post("/{cash_session_id}/close", response_model=CashSessionResponse)
async def close_cash_session(
    cash_session_id: uuid.UUID,
    payload: CloseCashSessionRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_sessions.close")),
    session: AsyncSession = Depends(get_db_session),
) -> CashSessionResponse:
    data = CloseCashSessionInput(efectivo_contado=payload.efectivo_contado)
    cash_session = await use_cases.close_cash_session(
        session, auth, cash_session_id, data, ip=_client_ip(request)
    )
    return CashSessionResponse.from_model(cash_session)


@router.post(
    "/{cash_session_id}/movements",
    response_model=CashMovementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_cash_movement(
    cash_session_id: uuid.UUID,
    payload: CashMovementCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_sessions.manage_movements")),
    session: AsyncSession = Depends(get_db_session),
) -> CashMovementResponse:
    data = CreateCashMovementInput(tipo=payload.tipo, monto=payload.monto, motivo=payload.motivo)
    movement = await use_cases.create_cash_movement(
        session, auth, cash_session_id, data, ip=_client_ip(request)
    )
    return CashMovementResponse.from_model(movement)
