"""
Endpoints de productos, variantes y su asociación con grupos de
modificadores (04_MODULE_01_SPEC.md §D.7, §D.8, §G).
"""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.products import product_modifiers, use_cases, variants
from gastroerp.application.products.dto import (
    CreateProductInput,
    CreateProductVariantInput,
    UpdateProductInput,
    UpdateProductVariantInput,
)
from gastroerp.core.security import require_permission
from gastroerp.domain.products.models import Product, ProductModifier, ProductVariant
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/products", tags=["products"])


class ProductCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    sku: str = Field(min_length=1, max_length=100)
    category_id: uuid.UUID
    precio_venta: Decimal = Field(gt=0)
    kitchen_station_id: uuid.UUID | None = None
    requiere_preparacion: bool = True
    tiene_receta: bool = False


class ProductUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    sku: str | None = Field(default=None, min_length=1, max_length=100)
    category_id: uuid.UUID | None = None
    precio_venta: Decimal | None = Field(default=None, gt=0)
    kitchen_station_id: uuid.UUID | None = None
    requiere_preparacion: bool | None = None
    tiene_receta: bool | None = None


class ProductResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    category_id: uuid.UUID
    kitchen_station_id: uuid.UUID | None
    nombre: str
    sku: str
    precio_venta: Decimal
    tiene_receta: bool
    requiere_preparacion: bool
    activo: bool
    disponible: bool

    @classmethod
    def from_model(cls, product: Product) -> "ProductResponse":
        return cls(
            id=product.id,
            company_id=product.company_id,
            category_id=product.category_id,
            kitchen_station_id=product.kitchen_station_id,
            nombre=product.nombre,
            sku=product.sku,
            precio_venta=product.precio_venta,
            tiene_receta=product.tiene_receta,
            requiere_preparacion=product.requiere_preparacion,
            activo=product.activo,
            disponible=product.disponible,
        )


class ProductVariantCreateRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    precio_venta_override: Decimal | None = Field(default=None, gt=0)
    sku: str | None = None
    kitchen_station_id: uuid.UUID | None = None


class ProductVariantUpdateRequest(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    precio_venta_override: Decimal | None = Field(default=None, gt=0)
    sku: str | None = None
    kitchen_station_id: uuid.UUID | None = None
    recipe_id: uuid.UUID | None = None


class ProductVariantResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    nombre: str
    precio_venta_override: Decimal | None
    sku: str | None
    kitchen_station_id: uuid.UUID | None
    recipe_id: uuid.UUID | None
    activo: bool

    @classmethod
    def from_model(cls, variant: ProductVariant) -> "ProductVariantResponse":
        return cls(
            id=variant.id,
            product_id=variant.product_id,
            nombre=variant.nombre,
            precio_venta_override=variant.precio_venta_override,
            sku=variant.sku,
            kitchen_station_id=variant.kitchen_station_id,
            recipe_id=variant.recipe_id,
            activo=variant.activo,
        )


class ProductModifierAttachRequest(BaseModel):
    modifier_group_id: uuid.UUID
    product_variant_id: uuid.UUID | None = None


class ProductModifierResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    modifier_group_id: uuid.UUID

    @classmethod
    def from_model(cls, association: ProductModifier) -> "ProductModifierResponse":
        return cls(
            id=association.id,
            product_id=association.product_id,
            product_variant_id=association.product_variant_id,
            modifier_group_id=association.modifier_group_id,
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# --------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------


@router.get("", response_model=Page[ProductResponse])
async def list_products(
    category_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("products.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[ProductResponse]:
    products, total = await use_cases.list_products(
        session, auth, category_id=category_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[ProductResponse.from_model(p) for p in products], total=total)


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("products.view")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    product = await use_cases.get_product(session, auth, product_id)
    return ProductResponse.from_model(product)


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    data = CreateProductInput(
        nombre=payload.nombre,
        sku=payload.sku,
        category_id=payload.category_id,
        precio_venta=payload.precio_venta,
        kitchen_station_id=payload.kitchen_station_id,
        requiere_preparacion=payload.requiere_preparacion,
        tiene_receta=payload.tiene_receta,
    )
    product = await use_cases.create_product(session, auth, data, ip=_client_ip(request))
    return ProductResponse.from_model(product)


@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    fields_set = payload.model_fields_set
    data = UpdateProductInput(
        nombre=payload.nombre,
        sku=payload.sku,
        category_id=payload.category_id,
        precio_venta=payload.precio_venta,
        kitchen_station_id=payload.kitchen_station_id,
        kitchen_station_id_provided="kitchen_station_id" in fields_set,
        requiere_preparacion=payload.requiere_preparacion,
        tiene_receta=payload.tiene_receta,
    )
    product = await use_cases.update_product(session, auth, product_id, data, ip=_client_ip(request))
    return ProductResponse.from_model(product)


@router.post("/{product_id}/activate", response_model=ProductResponse)
async def activate_product(
    product_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    product = await use_cases.activate_product(session, auth, product_id, ip=_client_ip(request))
    return ProductResponse.from_model(product)


@router.post("/{product_id}/deactivate", response_model=ProductResponse)
async def deactivate_product(
    product_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    product = await use_cases.deactivate_product(session, auth, product_id, ip=_client_ip(request))
    return ProductResponse.from_model(product)


@router.post("/{product_id}/toggle-availability", response_model=ProductResponse)
async def toggle_availability(
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    product = await use_cases.toggle_availability(session, auth, product_id)
    return ProductResponse.from_model(product)


# --------------------------------------------------------------------------
# Variants
# --------------------------------------------------------------------------


@router.get("/{product_id}/variants", response_model=Page[ProductVariantResponse])
async def list_variants(
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("products.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[ProductVariantResponse]:
    result, total = await variants.list_variants(
        session, auth, product_id, limit=pagination.limit, offset=pagination.offset
    )
    return Page(items=[ProductVariantResponse.from_model(v) for v in result], total=total)


@router.post(
    "/{product_id}/variants", response_model=ProductVariantResponse, status_code=status.HTTP_201_CREATED
)
async def create_variant(
    product_id: uuid.UUID,
    payload: ProductVariantCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductVariantResponse:
    data = CreateProductVariantInput(
        nombre=payload.nombre,
        precio_venta_override=payload.precio_venta_override,
        sku=payload.sku,
        kitchen_station_id=payload.kitchen_station_id,
    )
    variant = await variants.create_variant(session, auth, product_id, data, ip=_client_ip(request))
    return ProductVariantResponse.from_model(variant)


@router.patch("/{product_id}/variants/{variant_id}", response_model=ProductVariantResponse)
async def update_variant(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    payload: ProductVariantUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductVariantResponse:
    fields_set = payload.model_fields_set
    data = UpdateProductVariantInput(
        nombre=payload.nombre,
        precio_venta_override=payload.precio_venta_override,
        precio_venta_override_provided="precio_venta_override" in fields_set,
        sku=payload.sku,
        kitchen_station_id=payload.kitchen_station_id,
        kitchen_station_id_provided="kitchen_station_id" in fields_set,
        recipe_id=payload.recipe_id,
        recipe_id_provided="recipe_id" in fields_set,
    )
    variant = await variants.update_variant(
        session, auth, product_id, variant_id, data, ip=_client_ip(request)
    )
    return ProductVariantResponse.from_model(variant)


@router.delete("/{product_id}/variants/{variant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_variant(
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await variants.delete_variant(session, auth, product_id, variant_id, ip=_client_ip(request))


# --------------------------------------------------------------------------
# Product <-> modifier groups
# --------------------------------------------------------------------------


@router.get("/{product_id}/modifier-groups", response_model=list[ProductModifierResponse])
async def list_product_modifier_groups(
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("products.view")),
    session: AsyncSession = Depends(get_db_session),
) -> list[ProductModifierResponse]:
    associations = await product_modifiers.list_product_modifiers(session, auth, product_id)
    return [ProductModifierResponse.from_model(a) for a in associations]


@router.post(
    "/{product_id}/modifier-groups",
    response_model=ProductModifierResponse,
    status_code=status.HTTP_201_CREATED,
)
async def attach_modifier_group(
    product_id: uuid.UUID,
    payload: ProductModifierAttachRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> ProductModifierResponse:
    association = await product_modifiers.attach_modifier_group(
        session,
        auth,
        product_id,
        payload.modifier_group_id,
        product_variant_id=payload.product_variant_id,
        ip=_client_ip(request),
    )
    return ProductModifierResponse.from_model(association)


@router.delete(
    "/{product_id}/modifier-groups/{association_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def detach_modifier_group(
    product_id: uuid.UUID,
    association_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("products.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await product_modifiers.detach_modifier_group(
        session, auth, product_id, association_id, ip=_client_ip(request)
    )
