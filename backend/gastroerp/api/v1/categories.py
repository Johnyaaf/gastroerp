"""Endpoints de categorías (04_MODULE_01_SPEC.md §D.6, §G)."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.categories import use_cases
from gastroerp.application.categories.dto import CreateCategoryInput, UpdateCategoryInput
from gastroerp.core.security import require_permission
from gastroerp.domain.categories.models import Category
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/categories", tags=["categories"])


class CategoryCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    parent_id: uuid.UUID | None = None
    orden: int = 0


class CategoryUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: uuid.UUID | None = None
    orden: int | None = None


class CategoryResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    parent_id: uuid.UUID | None
    nombre: str
    orden: int
    activo: bool

    @classmethod
    def from_model(cls, category: Category) -> "CategoryResponse":
        return cls(
            id=category.id,
            company_id=category.company_id,
            parent_id=category.parent_id,
            nombre=category.nombre,
            orden=category.orden,
            activo=category.activo,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[CategoryResponse])
async def list_categories(
    auth: AuthContext = Depends(require_permission("categories.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[CategoryResponse]:
    categories, total = await use_cases.list_categories(
        session, auth, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[CategoryResponse.from_model(c) for c in categories], total=total)


@router.get("/{category_id}", response_model=CategoryResponse)
async def get_category(
    category_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("categories.view")),
    session: AsyncSession = Depends(get_db_session),
) -> CategoryResponse:
    category = await use_cases.get_category(session, auth, category_id)
    return CategoryResponse.from_model(category)


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("categories.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CategoryResponse:
    data = CreateCategoryInput(nombre=payload.nombre, parent_id=payload.parent_id, orden=payload.orden)
    category = await use_cases.create_category(session, auth, data, ip=_client_ip(request))
    return CategoryResponse.from_model(category)


@router.patch("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: uuid.UUID,
    payload: CategoryUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("categories.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CategoryResponse:
    fields_set = payload.model_fields_set
    data = UpdateCategoryInput(
        nombre=payload.nombre,
        parent_id=payload.parent_id,
        parent_id_provided="parent_id" in fields_set,
        orden=payload.orden,
    )
    category = await use_cases.update_category(session, auth, category_id, data, ip=_client_ip(request))
    return CategoryResponse.from_model(category)


@router.post("/{category_id}/deactivate", response_model=CategoryResponse)
async def deactivate_category(
    category_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("categories.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CategoryResponse:
    category = await use_cases.deactivate_category(session, auth, category_id, ip=_client_ip(request))
    return CategoryResponse.from_model(category)


@router.post("/{category_id}/activate", response_model=CategoryResponse)
async def activate_category(
    category_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("categories.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> CategoryResponse:
    category = await use_cases.activate_category(session, auth, category_id, ip=_client_ip(request))
    return CategoryResponse.from_model(category)
