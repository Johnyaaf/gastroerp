"""Endpoints de recetas (10_MODULE_04_SPEC.md §D, §E, §H, Incremento 2)."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.recipes import use_cases
from gastroerp.application.recipes.dto import CreateRecipeInput, RecipeItemInput, UpdateRecipeInput
from gastroerp.core.security import require_permission
from gastroerp.domain.recipes.models import Recipe, RecipeItem
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/recipes", tags=["recipes"])


class RecipeItemPayload(BaseModel):
    ingredient_id: uuid.UUID
    cantidad: Decimal = Field(gt=0)
    unit_of_measure_id: uuid.UUID
    merma_pct: Decimal = Field(ge=0, lt=1, default=Decimal("0"))
    es_opcional: bool = False
    es_descontable: bool = True


class RecipeCreateRequest(BaseModel):
    product_id: uuid.UUID
    rendimiento_porciones: int = Field(ge=1)
    items: list[RecipeItemPayload] = Field(min_length=1)


class RecipeUpdateRequest(BaseModel):
    rendimiento_porciones: int = Field(ge=1)
    items: list[RecipeItemPayload] = Field(min_length=1)


class RecipeItemResponse(BaseModel):
    id: uuid.UUID
    ingredient_id: uuid.UUID
    cantidad: Decimal
    unit_of_measure_id: uuid.UUID
    merma_pct: Decimal
    es_opcional: bool
    es_descontable: bool

    @classmethod
    def from_model(cls, item: RecipeItem) -> "RecipeItemResponse":
        return cls(
            id=item.id,
            ingredient_id=item.ingredient_id,
            cantidad=item.cantidad,
            unit_of_measure_id=item.unit_of_measure_id,
            merma_pct=item.merma_pct,
            es_opcional=item.es_opcional,
            es_descontable=item.es_descontable,
        )


class RecipeResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    version: int
    vigente_desde: str
    vigente_hasta: str | None
    rendimiento_porciones: int
    items: list[RecipeItemResponse]

    @classmethod
    def from_model(cls, recipe: Recipe, items: list[RecipeItem]) -> "RecipeResponse":
        return cls(
            id=recipe.id,
            product_id=recipe.product_id,
            version=recipe.version,
            vigente_desde=recipe.vigente_desde.isoformat(),
            vigente_hasta=recipe.vigente_hasta.isoformat() if recipe.vigente_hasta else None,
            rendimiento_porciones=recipe.rendimiento_porciones,
            items=[RecipeItemResponse.from_model(item) for item in items],
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_item_inputs(items: list[RecipeItemPayload]) -> list[RecipeItemInput]:
    return [
        RecipeItemInput(
            ingredient_id=item.ingredient_id,
            cantidad=item.cantidad,
            unit_of_measure_id=item.unit_of_measure_id,
            merma_pct=item.merma_pct,
            es_opcional=item.es_opcional,
            es_descontable=item.es_descontable,
        )
        for item in items
    ]


@router.get("", response_model=Page[RecipeResponse])
async def list_recipes(
    product_id: uuid.UUID | None = Query(default=None),
    incluir_historial: bool = Query(default=False),
    auth: AuthContext = Depends(require_permission("recipes.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[RecipeResponse]:
    recipes, total = await use_cases.list_recipes(
        session,
        auth,
        product_id=product_id,
        incluir_historial=incluir_historial,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    responses = []
    for recipe in recipes:
        items = await use_cases.get_recipe_items(session, recipe.id)
        responses.append(RecipeResponse.from_model(recipe, items))
    return Page(items=responses, total=total)


@router.get("/{recipe_id}", response_model=RecipeResponse)
async def get_recipe(
    recipe_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("recipes.view")),
    session: AsyncSession = Depends(get_db_session),
) -> RecipeResponse:
    recipe = await use_cases.get_recipe(session, auth, recipe_id)
    items = await use_cases.get_recipe_items(session, recipe.id)
    return RecipeResponse.from_model(recipe, items)


@router.post("", response_model=RecipeResponse, status_code=status.HTTP_201_CREATED)
async def create_recipe(
    payload: RecipeCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("recipes.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> RecipeResponse:
    data = CreateRecipeInput(
        product_id=payload.product_id,
        rendimiento_porciones=payload.rendimiento_porciones,
        items=_to_item_inputs(payload.items),
    )
    recipe = await use_cases.create_recipe(session, auth, data, ip=_client_ip(request))
    items = await use_cases.get_recipe_items(session, recipe.id)
    return RecipeResponse.from_model(recipe, items)


@router.patch("/{recipe_id}", response_model=RecipeResponse)
async def update_recipe(
    recipe_id: uuid.UUID,
    payload: RecipeUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("recipes.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> RecipeResponse:
    data = UpdateRecipeInput(
        rendimiento_porciones=payload.rendimiento_porciones,
        items=_to_item_inputs(payload.items),
    )
    recipe = await use_cases.update_recipe(session, auth, recipe_id, data, ip=_client_ip(request))
    items = await use_cases.get_recipe_items(session, recipe.id)
    return RecipeResponse.from_model(recipe, items)
