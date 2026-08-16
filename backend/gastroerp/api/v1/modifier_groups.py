"""Endpoints de grupos de modificadores y modificadores (04_MODULE_01_SPEC.md §D.9, §G)."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.modifier_groups import use_cases
from gastroerp.application.modifier_groups.dto import (
    CreateModifierGroupInput,
    CreateModifierInput,
    UpdateModifierGroupInput,
    UpdateModifierInput,
)
from gastroerp.core.security import require_permission
from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/modifier-groups", tags=["modifier-groups"])


class ModifierGroupCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    tipo_seleccion: str
    obligatorio: bool = False
    min_selecciones: int = Field(default=0, ge=0)
    max_selecciones: int = Field(default=1, ge=1)


class ModifierGroupUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    tipo_seleccion: str | None = None
    obligatorio: bool | None = None
    min_selecciones: int | None = Field(default=None, ge=0)
    max_selecciones: int | None = Field(default=None, ge=1)


class ModifierGroupResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    nombre: str
    tipo_seleccion: str
    obligatorio: bool
    min_selecciones: int
    max_selecciones: int
    activo: bool

    @classmethod
    def from_model(cls, group: ModifierGroup) -> "ModifierGroupResponse":
        return cls(
            id=group.id,
            company_id=group.company_id,
            nombre=group.nombre,
            tipo_seleccion=group.tipo_seleccion,
            obligatorio=group.obligatorio,
            min_selecciones=group.min_selecciones,
            max_selecciones=group.max_selecciones,
            activo=group.activo,
        )


class ModifierCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    precio_adicional: Decimal = Field(default=Decimal("0"), ge=0)
    ingredient_id: uuid.UUID | None = None
    cantidad_ingrediente: Decimal | None = None


class ModifierUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    precio_adicional: Decimal | None = Field(default=None, ge=0)
    ingredient_id: uuid.UUID | None = None
    cantidad_ingrediente: Decimal | None = None


class ModifierResponse(BaseModel):
    id: uuid.UUID
    modifier_group_id: uuid.UUID
    nombre: str
    precio_adicional: Decimal
    ingredient_id: uuid.UUID | None
    cantidad_ingrediente: Decimal | None
    activo: bool

    @classmethod
    def from_model(cls, modifier: Modifier) -> "ModifierResponse":
        return cls(
            id=modifier.id,
            modifier_group_id=modifier.modifier_group_id,
            nombre=modifier.nombre,
            precio_adicional=modifier.precio_adicional,
            ingredient_id=modifier.ingredient_id,
            cantidad_ingrediente=modifier.cantidad_ingrediente,
            activo=modifier.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# --------------------------------------------------------------------------
# Modifier groups
# --------------------------------------------------------------------------


@router.get("", response_model=Page[ModifierGroupResponse])
async def list_modifier_groups(
    auth: AuthContext = Depends(require_permission("modifier_groups.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[ModifierGroupResponse]:
    groups, total = await use_cases.list_modifier_groups(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[ModifierGroupResponse.from_model(g) for g in groups], total=total)


@router.get("/{group_id}", response_model=ModifierGroupResponse)
async def get_modifier_group(
    group_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("modifier_groups.view")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierGroupResponse:
    group = await use_cases.get_modifier_group(session, auth, group_id)
    return ModifierGroupResponse.from_model(group)


@router.post("", response_model=ModifierGroupResponse, status_code=status.HTTP_201_CREATED)
async def create_modifier_group(
    payload: ModifierGroupCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierGroupResponse:
    data = CreateModifierGroupInput(
        nombre=payload.nombre,
        tipo_seleccion=payload.tipo_seleccion,
        obligatorio=payload.obligatorio,
        min_selecciones=payload.min_selecciones,
        max_selecciones=payload.max_selecciones,
    )
    group = await use_cases.create_modifier_group(session, auth, data, ip=_client_ip(request))
    return ModifierGroupResponse.from_model(group)


@router.patch("/{group_id}", response_model=ModifierGroupResponse)
async def update_modifier_group(
    group_id: uuid.UUID,
    payload: ModifierGroupUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierGroupResponse:
    data = UpdateModifierGroupInput(
        nombre=payload.nombre,
        tipo_seleccion=payload.tipo_seleccion,
        obligatorio=payload.obligatorio,
        min_selecciones=payload.min_selecciones,
        max_selecciones=payload.max_selecciones,
    )
    group = await use_cases.update_modifier_group(
        session, auth, group_id, data, ip=_client_ip(request)
    )
    return ModifierGroupResponse.from_model(group)


@router.post("/{group_id}/deactivate", response_model=ModifierGroupResponse)
async def deactivate_modifier_group(
    group_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierGroupResponse:
    group = await use_cases.deactivate_modifier_group(session, auth, group_id, ip=_client_ip(request))
    return ModifierGroupResponse.from_model(group)


@router.post("/{group_id}/activate", response_model=ModifierGroupResponse)
async def activate_modifier_group(
    group_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierGroupResponse:
    group = await use_cases.activate_modifier_group(session, auth, group_id, ip=_client_ip(request))
    return ModifierGroupResponse.from_model(group)


# --------------------------------------------------------------------------
# Modifiers (dentro de un grupo)
# --------------------------------------------------------------------------


@router.get("/{group_id}/modifiers", response_model=Page[ModifierResponse])
async def list_modifiers(
    group_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("modifier_groups.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[ModifierResponse]:
    modifiers, total = await use_cases.list_modifiers(
        session, auth, group_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[ModifierResponse.from_model(m) for m in modifiers], total=total)


@router.post(
    "/{group_id}/modifiers", response_model=ModifierResponse, status_code=status.HTTP_201_CREATED
)
async def create_modifier(
    group_id: uuid.UUID,
    payload: ModifierCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierResponse:
    data = CreateModifierInput(
        nombre=payload.nombre,
        precio_adicional=payload.precio_adicional,
        ingredient_id=payload.ingredient_id,
        cantidad_ingrediente=payload.cantidad_ingrediente,
    )
    modifier = await use_cases.create_modifier(session, auth, group_id, data, ip=_client_ip(request))
    return ModifierResponse.from_model(modifier)


@router.patch("/{group_id}/modifiers/{modifier_id}", response_model=ModifierResponse)
async def update_modifier(
    group_id: uuid.UUID,
    modifier_id: uuid.UUID,
    payload: ModifierUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierResponse:
    fields_set = payload.model_fields_set
    data = UpdateModifierInput(
        nombre=payload.nombre,
        precio_adicional=payload.precio_adicional,
        ingredient_id=payload.ingredient_id,
        ingredient_id_provided="ingredient_id" in fields_set,
        cantidad_ingrediente=payload.cantidad_ingrediente,
        cantidad_ingrediente_provided="cantidad_ingrediente" in fields_set,
    )
    modifier = await use_cases.update_modifier(
        session, auth, group_id, modifier_id, data, ip=_client_ip(request)
    )
    return ModifierResponse.from_model(modifier)


@router.post("/{group_id}/modifiers/{modifier_id}/deactivate", response_model=ModifierResponse)
async def deactivate_modifier(
    group_id: uuid.UUID,
    modifier_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierResponse:
    modifier = await use_cases.deactivate_modifier(
        session, auth, group_id, modifier_id, ip=_client_ip(request)
    )
    return ModifierResponse.from_model(modifier)


@router.post("/{group_id}/modifiers/{modifier_id}/activate", response_model=ModifierResponse)
async def activate_modifier(
    group_id: uuid.UUID,
    modifier_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("modifier_groups.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ModifierResponse:
    modifier = await use_cases.activate_modifier(
        session, auth, group_id, modifier_id, ip=_client_ip(request)
    )
    return ModifierResponse.from_model(modifier)
