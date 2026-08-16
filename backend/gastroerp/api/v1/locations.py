"""Endpoints de locales (04_MODULE_01_SPEC.md §D.3, §G)."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.locations import use_cases
from gastroerp.application.locations.dto import CreateLocationInput, UpdateLocationInput
from gastroerp.core.security import require_permission
from gastroerp.domain.locations.models import Location
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/locations", tags=["locations"])


class LocationCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    direccion: str | None = None
    moneda: str = Field(default="CLP", max_length=3)
    zona_horaria: str = Field(default="America/Santiago", max_length=50)


class LocationUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    direccion: str | None = None
    moneda: str | None = Field(default=None, max_length=3)
    zona_horaria: str | None = Field(default=None, max_length=50)


class LocationResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    nombre: str
    direccion: str | None
    moneda: str
    zona_horaria: str
    activo: bool

    @classmethod
    def from_model(cls, location: Location) -> "LocationResponse":
        return cls(
            id=location.id,
            company_id=location.company_id,
            nombre=location.nombre,
            direccion=location.direccion,
            moneda=location.moneda,
            zona_horaria=location.zona_horaria,
            activo=location.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[LocationResponse])
async def list_locations(
    activo: bool | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("locations.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[LocationResponse]:
    locations, total = await use_cases.list_locations(
        session, auth, limit=pagination.limit, offset=pagination.offset, activo=activo
    )
    return Page(items=[LocationResponse.from_model(l) for l in locations], total=total)


@router.get("/{location_id}", response_model=LocationResponse)
async def get_location(
    location_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("locations.view")),
    session: AsyncSession = Depends(get_db_session),
) -> LocationResponse:
    location = await use_cases.get_location(session, auth, location_id)
    return LocationResponse.from_model(location)


@router.post("", response_model=LocationResponse, status_code=status.HTTP_201_CREATED)
async def create_location(
    payload: LocationCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("locations.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> LocationResponse:
    data = CreateLocationInput(
        nombre=payload.nombre,
        direccion=payload.direccion,
        moneda=payload.moneda,
        zona_horaria=payload.zona_horaria,
    )
    location = await use_cases.create_location(session, auth, data, ip=_client_ip(request))
    return LocationResponse.from_model(location)


@router.patch("/{location_id}", response_model=LocationResponse)
async def update_location(
    location_id: uuid.UUID,
    payload: LocationUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("locations.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> LocationResponse:
    data = UpdateLocationInput(
        nombre=payload.nombre,
        direccion=payload.direccion,
        moneda=payload.moneda,
        zona_horaria=payload.zona_horaria,
    )
    location = await use_cases.update_location(session, auth, location_id, data, ip=_client_ip(request))
    return LocationResponse.from_model(location)


@router.post("/{location_id}/deactivate", response_model=LocationResponse)
async def deactivate_location(
    location_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("locations.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> LocationResponse:
    location = await use_cases.deactivate_location(session, auth, location_id, ip=_client_ip(request))
    return LocationResponse.from_model(location)


@router.post("/{location_id}/activate", response_model=LocationResponse)
async def activate_location(
    location_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("locations.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> LocationResponse:
    location = await use_cases.activate_location(session, auth, location_id, ip=_client_ip(request))
    return LocationResponse.from_model(location)
