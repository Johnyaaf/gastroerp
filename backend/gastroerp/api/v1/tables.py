"""Endpoints de mesas (04_MODULE_01_SPEC.md §D.10, §G)."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.tables import use_cases
from gastroerp.application.tables.dto import CreateTableInput, UpdateTableInput
from gastroerp.core.security import require_permission
from gastroerp.domain.tables.models import Table
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/tables", tags=["tables"])


class TableCreateRequest(BaseModel):
    location_id: uuid.UUID
    numero: int
    capacidad: int = Field(gt=0)
    nombre: str | None = None
    zona: str | None = None
    posicion_x: Decimal | None = None
    posicion_y: Decimal | None = None


class TableUpdateRequest(BaseModel):
    numero: int | None = None
    capacidad: int | None = Field(default=None, gt=0)
    nombre: str | None = None
    zona: str | None = None
    posicion_x: Decimal | None = None
    posicion_y: Decimal | None = None


class TableResponse(BaseModel):
    id: uuid.UUID
    location_id: uuid.UUID
    numero: int
    nombre: str | None
    zona: str | None
    capacidad: int
    posicion_x: Decimal | None
    posicion_y: Decimal | None
    estado: str
    activo: bool

    @classmethod
    def from_model(cls, table: Table) -> "TableResponse":
        return cls(
            id=table.id,
            location_id=table.location_id,
            numero=table.numero,
            nombre=table.nombre,
            zona=table.zona,
            capacidad=table.capacidad,
            posicion_x=table.posicion_x,
            posicion_y=table.posicion_y,
            estado=table.estado,
            activo=table.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[TableResponse])
async def list_tables(
    location_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("tables.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[TableResponse]:
    tables, total = await use_cases.list_tables(
        session, auth, location_id=location_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[TableResponse.from_model(t) for t in tables], total=total)


@router.get("/{table_id}", response_model=TableResponse)
async def get_table(
    table_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("tables.view")),
    session: AsyncSession = Depends(get_db_session),
) -> TableResponse:
    table = await use_cases.get_table(session, auth, table_id)
    return TableResponse.from_model(table)


@router.post("", response_model=TableResponse, status_code=status.HTTP_201_CREATED)
async def create_table(
    payload: TableCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("tables.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> TableResponse:
    data = CreateTableInput(
        location_id=payload.location_id,
        numero=payload.numero,
        capacidad=payload.capacidad,
        nombre=payload.nombre,
        zona=payload.zona,
        posicion_x=payload.posicion_x,
        posicion_y=payload.posicion_y,
    )
    table = await use_cases.create_table(session, auth, data, ip=_client_ip(request))
    return TableResponse.from_model(table)


@router.patch("/{table_id}", response_model=TableResponse)
async def update_table(
    table_id: uuid.UUID,
    payload: TableUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("tables.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> TableResponse:
    data = UpdateTableInput(
        numero=payload.numero,
        capacidad=payload.capacidad,
        nombre=payload.nombre,
        zona=payload.zona,
        posicion_x=payload.posicion_x,
        posicion_y=payload.posicion_y,
    )
    table = await use_cases.update_table(session, auth, table_id, data, ip=_client_ip(request))
    return TableResponse.from_model(table)


@router.post("/{table_id}/deactivate", response_model=TableResponse)
async def deactivate_table(
    table_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("tables.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> TableResponse:
    table = await use_cases.deactivate_table(session, auth, table_id, ip=_client_ip(request))
    return TableResponse.from_model(table)


@router.post("/{table_id}/activate", response_model=TableResponse)
async def activate_table(
    table_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("tables.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> TableResponse:
    table = await use_cases.activate_table(session, auth, table_id, ip=_client_ip(request))
    return TableResponse.from_model(table)
