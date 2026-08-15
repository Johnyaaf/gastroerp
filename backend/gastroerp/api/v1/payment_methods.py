"""Endpoints de medios de pago y terminales (04_MODULE_01_SPEC.md §D.12, §G)."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.payment_methods import use_cases
from gastroerp.application.payment_methods.dto import (
    CreatePaymentMethodInput,
    CreatePosTerminalInput,
    UpdatePaymentMethodInput,
    UpdatePosTerminalInput,
)
from gastroerp.core.security import require_permission
from gastroerp.domain.payment_methods.models import PaymentMethod, PosTerminal
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(tags=["payment-methods"])


class PaymentMethodCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    tipo: str


class PaymentMethodUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    tipo: str | None = None


class PaymentMethodResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    nombre: str
    tipo: str
    activo: bool

    @classmethod
    def from_model(cls, pm: PaymentMethod) -> "PaymentMethodResponse":
        return cls(id=pm.id, company_id=pm.company_id, nombre=pm.nombre, tipo=pm.tipo, activo=pm.activo)


class PosTerminalCreateRequest(BaseModel):
    location_id: uuid.UUID
    nombre: str = Field(min_length=1, max_length=100)
    proveedor: str | None = None
    codigo_comercio: str | None = None


class PosTerminalUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    proveedor: str | None = None
    codigo_comercio: str | None = None


class PosTerminalResponse(BaseModel):
    id: uuid.UUID
    location_id: uuid.UUID
    nombre: str
    proveedor: str | None
    codigo_comercio: str | None
    activo: bool

    @classmethod
    def from_model(cls, terminal: PosTerminal) -> "PosTerminalResponse":
        return cls(
            id=terminal.id,
            location_id=terminal.location_id,
            nombre=terminal.nombre,
            proveedor=terminal.proveedor,
            codigo_comercio=terminal.codigo_comercio,
            activo=terminal.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# --------------------------------------------------------------------------
# Payment methods
# --------------------------------------------------------------------------


@router.get("/payment-methods", response_model=Page[PaymentMethodResponse])
async def list_payment_methods(
    auth: AuthContext = Depends(require_permission("payment_methods.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[PaymentMethodResponse]:
    methods, total = await use_cases.list_payment_methods(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[PaymentMethodResponse.from_model(m) for m in methods], total=total)


@router.post("/payment-methods", response_model=PaymentMethodResponse, status_code=status.HTTP_201_CREATED)
async def create_payment_method(
    payload: PaymentMethodCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("payment_methods.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentMethodResponse:
    data = CreatePaymentMethodInput(nombre=payload.nombre, tipo=payload.tipo)
    pm = await use_cases.create_payment_method(session, auth, data, ip=_client_ip(request))
    return PaymentMethodResponse.from_model(pm)


@router.patch("/payment-methods/{payment_method_id}", response_model=PaymentMethodResponse)
async def update_payment_method(
    payment_method_id: uuid.UUID,
    payload: PaymentMethodUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("payment_methods.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentMethodResponse:
    data = UpdatePaymentMethodInput(nombre=payload.nombre, tipo=payload.tipo)
    pm = await use_cases.update_payment_method(
        session, auth, payment_method_id, data, ip=_client_ip(request)
    )
    return PaymentMethodResponse.from_model(pm)


@router.post("/payment-methods/{payment_method_id}/deactivate", response_model=PaymentMethodResponse)
async def deactivate_payment_method(
    payment_method_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("payment_methods.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentMethodResponse:
    pm = await use_cases.deactivate_payment_method(
        session, auth, payment_method_id, ip=_client_ip(request)
    )
    return PaymentMethodResponse.from_model(pm)


@router.post("/payment-methods/{payment_method_id}/activate", response_model=PaymentMethodResponse)
async def activate_payment_method(
    payment_method_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("payment_methods.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentMethodResponse:
    pm = await use_cases.activate_payment_method(
        session, auth, payment_method_id, ip=_client_ip(request)
    )
    return PaymentMethodResponse.from_model(pm)


# --------------------------------------------------------------------------
# POS terminals
# --------------------------------------------------------------------------


@router.get("/pos-terminals", response_model=Page[PosTerminalResponse])
async def list_pos_terminals(
    location_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("pos_terminals.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[PosTerminalResponse]:
    terminals, total = await use_cases.list_pos_terminals(
        session, auth, location_id=location_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[PosTerminalResponse.from_model(t) for t in terminals], total=total)


@router.post("/pos-terminals", response_model=PosTerminalResponse, status_code=status.HTTP_201_CREATED)
async def create_pos_terminal(
    payload: PosTerminalCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("pos_terminals.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PosTerminalResponse:
    data = CreatePosTerminalInput(
        location_id=payload.location_id,
        nombre=payload.nombre,
        proveedor=payload.proveedor,
        codigo_comercio=payload.codigo_comercio,
    )
    terminal = await use_cases.create_pos_terminal(session, auth, data, ip=_client_ip(request))
    return PosTerminalResponse.from_model(terminal)


@router.patch("/pos-terminals/{terminal_id}", response_model=PosTerminalResponse)
async def update_pos_terminal(
    terminal_id: uuid.UUID,
    payload: PosTerminalUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("pos_terminals.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PosTerminalResponse:
    data = UpdatePosTerminalInput(
        nombre=payload.nombre, proveedor=payload.proveedor, codigo_comercio=payload.codigo_comercio
    )
    terminal = await use_cases.update_pos_terminal(
        session, auth, terminal_id, data, ip=_client_ip(request)
    )
    return PosTerminalResponse.from_model(terminal)


@router.post("/pos-terminals/{terminal_id}/deactivate", response_model=PosTerminalResponse)
async def deactivate_pos_terminal(
    terminal_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("pos_terminals.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PosTerminalResponse:
    terminal = await use_cases.deactivate_pos_terminal(
        session, auth, terminal_id, ip=_client_ip(request)
    )
    return PosTerminalResponse.from_model(terminal)


@router.post("/pos-terminals/{terminal_id}/activate", response_model=PosTerminalResponse)
async def activate_pos_terminal(
    terminal_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("pos_terminals.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PosTerminalResponse:
    terminal = await use_cases.activate_pos_terminal(
        session, auth, terminal_id, ip=_client_ip(request)
    )
    return PosTerminalResponse.from_model(terminal)
