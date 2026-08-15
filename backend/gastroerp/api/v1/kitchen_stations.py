"""Endpoints de estaciones de cocina (04_MODULE_01_SPEC.md §D.11, §G)."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.kitchen_stations import use_cases
from gastroerp.application.kitchen_stations.dto import (
    CreateKitchenStationInput,
    UpdateKitchenStationInput,
)
from gastroerp.core.security import require_permission
from gastroerp.domain.kitchen_stations.models import KitchenStation
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/kitchen-stations", tags=["kitchen-stations"])


class KitchenStationCreateRequest(BaseModel):
    location_id: uuid.UUID
    nombre: str = Field(min_length=1, max_length=100)


class KitchenStationUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    activo: bool | None = None


class KitchenStationResponse(BaseModel):
    id: uuid.UUID
    location_id: uuid.UUID
    nombre: str
    activo: bool

    @classmethod
    def from_model(cls, station: KitchenStation) -> "KitchenStationResponse":
        return cls(
            id=station.id, location_id=station.location_id, nombre=station.nombre, activo=station.activo
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[KitchenStationResponse])
async def list_kitchen_stations(
    location_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("kitchen_stations.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[KitchenStationResponse]:
    stations, total = await use_cases.list_kitchen_stations(
        session, auth, location_id=location_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[KitchenStationResponse.from_model(s) for s in stations], total=total)


@router.post("", response_model=KitchenStationResponse, status_code=201)
async def create_kitchen_station(
    payload: KitchenStationCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("kitchen_stations.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> KitchenStationResponse:
    data = CreateKitchenStationInput(location_id=payload.location_id, nombre=payload.nombre)
    station = await use_cases.create_kitchen_station(session, auth, data, ip=_client_ip(request))
    return KitchenStationResponse.from_model(station)


@router.patch("/{station_id}", response_model=KitchenStationResponse)
async def update_kitchen_station(
    station_id: uuid.UUID,
    payload: KitchenStationUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("kitchen_stations.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> KitchenStationResponse:
    data = UpdateKitchenStationInput(nombre=payload.nombre, activo=payload.activo)
    station = await use_cases.update_kitchen_station(
        session, auth, station_id, data, ip=_client_ip(request)
    )
    return KitchenStationResponse.from_model(station)
