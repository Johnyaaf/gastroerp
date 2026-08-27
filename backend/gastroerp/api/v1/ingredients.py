"""Endpoints de ingredientes (10_MODULE_04_SPEC.md §D, §H)."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.ingredients import use_cases
from gastroerp.application.ingredients.dto import CreateIngredientInput, UpdateIngredientInput
from gastroerp.core.security import require_permission
from gastroerp.domain.ingredients.models import Ingredient
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/ingredients", tags=["ingredients"])


class IngredientCreateRequest(BaseModel):
    location_id: uuid.UUID
    nombre: str = Field(min_length=1, max_length=255)
    unit_of_measure_id: uuid.UUID
    stock_minimo: Decimal = Field(ge=0, default=Decimal("0"))


class IngredientUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    unit_of_measure_id: uuid.UUID | None = None
    stock_minimo: Decimal | None = Field(default=None, ge=0)


class IngredientResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    location_id: uuid.UUID
    nombre: str
    unit_of_measure_id: uuid.UUID
    stock_actual: Decimal
    costo_promedio_ponderado: Decimal
    stock_minimo: Decimal
    activo: bool

    @classmethod
    def from_model(cls, ingredient: Ingredient) -> "IngredientResponse":
        return cls(
            id=ingredient.id,
            company_id=ingredient.company_id,
            location_id=ingredient.location_id,
            nombre=ingredient.nombre,
            unit_of_measure_id=ingredient.unit_of_measure_id,
            stock_actual=ingredient.stock_actual,
            costo_promedio_ponderado=ingredient.costo_promedio_ponderado,
            stock_minimo=ingredient.stock_minimo,
            activo=ingredient.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[IngredientResponse])
async def list_ingredients(
    location_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("ingredients.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[IngredientResponse]:
    ingredients, total = await use_cases.list_ingredients(
        session, auth, location_id=location_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[IngredientResponse.from_model(i) for i in ingredients], total=total)


@router.get("/{ingredient_id}", response_model=IngredientResponse)
async def get_ingredient(
    ingredient_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("ingredients.view")),
    session: AsyncSession = Depends(get_db_session),
) -> IngredientResponse:
    ingredient = await use_cases.get_ingredient(session, auth, ingredient_id)
    return IngredientResponse.from_model(ingredient)


@router.post("", response_model=IngredientResponse, status_code=status.HTTP_201_CREATED)
async def create_ingredient(
    payload: IngredientCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("ingredients.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> IngredientResponse:
    data = CreateIngredientInput(
        location_id=payload.location_id,
        nombre=payload.nombre,
        unit_of_measure_id=payload.unit_of_measure_id,
        stock_minimo=payload.stock_minimo,
    )
    ingredient = await use_cases.create_ingredient(session, auth, data, ip=_client_ip(request))
    return IngredientResponse.from_model(ingredient)


@router.patch("/{ingredient_id}", response_model=IngredientResponse)
async def update_ingredient(
    ingredient_id: uuid.UUID,
    payload: IngredientUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("ingredients.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> IngredientResponse:
    data = UpdateIngredientInput(
        nombre=payload.nombre,
        unit_of_measure_id=payload.unit_of_measure_id,
        stock_minimo=payload.stock_minimo,
    )
    ingredient = await use_cases.update_ingredient(
        session, auth, ingredient_id, data, ip=_client_ip(request)
    )
    return IngredientResponse.from_model(ingredient)


@router.post("/{ingredient_id}/deactivate", response_model=IngredientResponse)
async def deactivate_ingredient(
    ingredient_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("ingredients.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> IngredientResponse:
    ingredient = await use_cases.deactivate_ingredient(
        session, auth, ingredient_id, ip=_client_ip(request)
    )
    return IngredientResponse.from_model(ingredient)


@router.post("/{ingredient_id}/activate", response_model=IngredientResponse)
async def activate_ingredient(
    ingredient_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("ingredients.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> IngredientResponse:
    ingredient = await use_cases.activate_ingredient(
        session, auth, ingredient_id, ip=_client_ip(request)
    )
    return IngredientResponse.from_model(ingredient)
