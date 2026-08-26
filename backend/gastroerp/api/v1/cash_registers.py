"""
Endpoints de cajas físicas/lógicas (08_MODULE_03_CAJA_SPEC.md §H, gap real
encontrado al cerrar el Incremento 1: sin esto no existía ninguna vía de
crear una caja real, y `POST /cash-sessions` quedaba inutilizable en
producción). Mismo patrón CRUD estándar de `api/v1/tables.py`
(location-scoped, activar/desactivar como acciones separadas).
"""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cash import use_cases
from gastroerp.application.cash.dto import CreateCashRegisterInput, UpdateCashRegisterInput
from gastroerp.core.security import require_permission
from gastroerp.domain.cash.models import CashRegister
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/cash-registers", tags=["cash-registers"])


class CashRegisterCreateRequest(BaseModel):
    location_id: uuid.UUID
    nombre: str = Field(min_length=1, max_length=100)


class CashRegisterUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)


class CashRegisterResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    location_id: uuid.UUID
    nombre: str
    activo: bool

    @classmethod
    def from_model(cls, register: CashRegister) -> "CashRegisterResponse":
        return cls(
            id=register.id,
            company_id=register.company_id,
            location_id=register.location_id,
            nombre=register.nombre,
            activo=register.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[CashRegisterResponse])
async def list_cash_registers(
    location_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("cash_registers.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[CashRegisterResponse]:
    registers, total = await use_cases.list_cash_registers(
        session, auth, location_id=location_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[CashRegisterResponse.from_model(r) for r in registers], total=total)


@router.post("", response_model=CashRegisterResponse, status_code=status.HTTP_201_CREATED)
async def create_cash_register(
    payload: CashRegisterCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_registers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CashRegisterResponse:
    data = CreateCashRegisterInput(location_id=payload.location_id, nombre=payload.nombre)
    register = await use_cases.create_cash_register(session, auth, data, ip=_client_ip(request))
    return CashRegisterResponse.from_model(register)


@router.patch("/{register_id}", response_model=CashRegisterResponse)
async def update_cash_register(
    register_id: uuid.UUID,
    payload: CashRegisterUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_registers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CashRegisterResponse:
    data = UpdateCashRegisterInput(nombre=payload.nombre)
    register = await use_cases.update_cash_register(
        session, auth, register_id, data, ip=_client_ip(request)
    )
    return CashRegisterResponse.from_model(register)


@router.post("/{register_id}/deactivate", response_model=CashRegisterResponse)
async def deactivate_cash_register(
    register_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_registers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CashRegisterResponse:
    register = await use_cases.deactivate_cash_register(session, auth, register_id, ip=_client_ip(request))
    return CashRegisterResponse.from_model(register)


@router.post("/{register_id}/activate", response_model=CashRegisterResponse)
async def activate_cash_register(
    register_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("cash_registers.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CashRegisterResponse:
    register = await use_cases.activate_cash_register(session, auth, register_id, ip=_client_ip(request))
    return CashRegisterResponse.from_model(register)
