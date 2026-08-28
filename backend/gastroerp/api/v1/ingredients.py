"""Endpoints de ingredientes (10_MODULE_04_SPEC.md v1.5 §D, §H). Company-scoped
desde la corrección v1.3 — ver `domain/ingredients/models.py`. `/stocks`
(Incremento 4, v1.5 §K.4) es de solo lectura — el ajuste manual de
`stock_minimo`/`stock_actual` (borrador §H, `PATCH .../stocks/{location_id}`)
sigue sin construirse, no fue pedido en ningún incremento todavía."""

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
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/ingredients", tags=["ingredients"])


class IngredientCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    unit_of_measure_id: uuid.UUID


class IngredientUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    unit_of_measure_id: uuid.UUID | None = None


class IngredientResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    nombre: str
    unit_of_measure_id: uuid.UUID
    activo: bool

    @classmethod
    def from_model(cls, ingredient: Ingredient) -> "IngredientResponse":
        return cls(
            id=ingredient.id,
            company_id=ingredient.company_id,
            nombre=ingredient.nombre,
            unit_of_measure_id=ingredient.unit_of_measure_id,
            activo=ingredient.activo,
        )


class IngredientStockResponse(BaseModel):
    id: uuid.UUID
    ingredient_id: uuid.UUID
    location_id: uuid.UUID
    stock_actual: Decimal
    costo_promedio_ponderado: Decimal
    stock_minimo: Decimal

    @classmethod
    def from_model(cls, stock: IngredientStock) -> "IngredientStockResponse":
        return cls(
            id=stock.id,
            ingredient_id=stock.ingredient_id,
            location_id=stock.location_id,
            stock_actual=stock.stock_actual,
            costo_promedio_ponderado=stock.costo_promedio_ponderado,
            stock_minimo=stock.stock_minimo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[IngredientResponse])
async def list_ingredients(
    auth: AuthContext = Depends(require_permission("ingredients.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[IngredientResponse]:
    ingredients, total = await use_cases.list_ingredients(
        session, auth, limit=pagination.limit, offset=pagination.offset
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


@router.get("/{ingredient_id}/stocks", response_model=Page[IngredientStockResponse])
async def list_ingredient_stocks(
    ingredient_id: uuid.UUID,
    location_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("inventory.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[IngredientStockResponse]:
    stocks, total = await use_cases.list_ingredient_stocks(
        session,
        auth,
        ingredient_id,
        location_id=location_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page(items=[IngredientStockResponse.from_model(s) for s in stocks], total=total)


@router.post("", response_model=IngredientResponse, status_code=status.HTTP_201_CREATED)
async def create_ingredient(
    payload: IngredientCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("ingredients.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> IngredientResponse:
    data = CreateIngredientInput(
        nombre=payload.nombre,
        unit_of_measure_id=payload.unit_of_measure_id,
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
