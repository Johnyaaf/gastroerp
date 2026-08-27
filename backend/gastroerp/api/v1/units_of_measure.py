"""Endpoints de unidades de medida (10_MODULE_04_SPEC.md §D, §H)."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.units_of_measure import use_cases
from gastroerp.application.units_of_measure.dto import (
    CreateUnitOfMeasureInput,
    UpdateUnitOfMeasureInput,
)
from gastroerp.core.security import require_permission
from gastroerp.domain.units_of_measure.models import UnitOfMeasure
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/units-of-measure", tags=["units-of-measure"])


class UnitOfMeasureCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=50)


class UnitOfMeasureUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=50)


class UnitOfMeasureResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    nombre: str
    activo: bool

    @classmethod
    def from_model(cls, unit: UnitOfMeasure) -> "UnitOfMeasureResponse":
        return cls(id=unit.id, company_id=unit.company_id, nombre=unit.nombre, activo=unit.activo)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[UnitOfMeasureResponse])
async def list_units_of_measure(
    auth: AuthContext = Depends(require_permission("units_of_measure.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[UnitOfMeasureResponse]:
    units, total = await use_cases.list_units_of_measure(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[UnitOfMeasureResponse.from_model(u) for u in units], total=total)


@router.post("", response_model=UnitOfMeasureResponse, status_code=status.HTTP_201_CREATED)
async def create_unit_of_measure(
    payload: UnitOfMeasureCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("units_of_measure.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> UnitOfMeasureResponse:
    data = CreateUnitOfMeasureInput(nombre=payload.nombre)
    unit = await use_cases.create_unit_of_measure(session, auth, data, ip=_client_ip(request))
    return UnitOfMeasureResponse.from_model(unit)


@router.patch("/{unit_id}", response_model=UnitOfMeasureResponse)
async def update_unit_of_measure(
    unit_id: uuid.UUID,
    payload: UnitOfMeasureUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("units_of_measure.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> UnitOfMeasureResponse:
    data = UpdateUnitOfMeasureInput(nombre=payload.nombre)
    unit = await use_cases.update_unit_of_measure(session, auth, unit_id, data, ip=_client_ip(request))
    return UnitOfMeasureResponse.from_model(unit)


@router.post("/{unit_id}/deactivate", response_model=UnitOfMeasureResponse)
async def deactivate_unit_of_measure(
    unit_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("units_of_measure.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> UnitOfMeasureResponse:
    unit = await use_cases.deactivate_unit_of_measure(session, auth, unit_id, ip=_client_ip(request))
    return UnitOfMeasureResponse.from_model(unit)


@router.post("/{unit_id}/activate", response_model=UnitOfMeasureResponse)
async def activate_unit_of_measure(
    unit_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("units_of_measure.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> UnitOfMeasureResponse:
    unit = await use_cases.activate_unit_of_measure(session, auth, unit_id, ip=_client_ip(request))
    return UnitOfMeasureResponse.from_model(unit)
