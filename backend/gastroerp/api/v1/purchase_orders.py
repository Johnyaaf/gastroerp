"""Endpoints de órdenes de compra / ítems de orden de compra
(12_MODULE_05_SPEC.md v1.0 §D, §E, §H, Incremento 1). Location-scoped,
mismo patrón que `api/v1/orders.py` (header + detalle con ítems anidados).

Sin sub-endpoints por ítem (§H, decisión ya cerrada del documento):
`PATCH /purchase-orders/{id}` acepta un `items` opcional que, si viene, es
un reemplazo COMPLETO del set de `purchase_items` — la única forma de
agregar/editar/quitar ítems mientras la orden esté en `borrador`."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.purchase_orders import use_cases
from gastroerp.application.purchase_orders.dto import (
    CreatePurchaseOrderInput,
    PurchaseItemInput,
    UpdatePurchaseOrderInput,
)
from gastroerp.application.purchase_orders.use_cases import PurchaseOrderDetail
from gastroerp.core.security import require_permission
from gastroerp.domain.purchase_orders.models import PurchaseItem, PurchaseOrder
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])


class PurchaseItemInputRequest(BaseModel):
    ingredient_id: uuid.UUID
    cantidad_pedida: Decimal = Field(gt=0)
    costo_unitario_estimado: Decimal = Field(ge=0)


class PurchaseOrderCreateRequest(BaseModel):
    location_id: uuid.UUID
    supplier_id: uuid.UUID
    fecha: date
    items: list[PurchaseItemInputRequest] = Field(default_factory=list)


class PurchaseOrderUpdateRequest(BaseModel):
    supplier_id: uuid.UUID | None = None
    fecha: date | None = None
    # Omitido (`None`) = no tocar los ítems. Presente = reemplazo completo,
    # incluso `[]` para vaciar la orden.
    items: list[PurchaseItemInputRequest] | None = None


class PurchaseItemResponse(BaseModel):
    id: uuid.UUID
    purchase_order_id: uuid.UUID
    ingredient_id: uuid.UUID
    cantidad_pedida: Decimal
    costo_unitario_estimado: Decimal

    @classmethod
    def from_model(cls, item: PurchaseItem) -> "PurchaseItemResponse":
        return cls(
            id=item.id,
            purchase_order_id=item.purchase_order_id,
            ingredient_id=item.ingredient_id,
            cantidad_pedida=item.cantidad_pedida,
            costo_unitario_estimado=item.costo_unitario_estimado,
        )


class PurchaseOrderResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    location_id: uuid.UUID
    supplier_id: uuid.UUID
    usuario_id: uuid.UUID
    estado: str
    fecha: date
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, order: PurchaseOrder) -> "PurchaseOrderResponse":
        return cls(
            id=order.id,
            company_id=order.company_id,
            location_id=order.location_id,
            supplier_id=order.supplier_id,
            usuario_id=order.usuario_id,
            estado=order.estado,
            fecha=order.fecha,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )


class PurchaseOrderDetailResponse(PurchaseOrderResponse):
    items: list[PurchaseItemResponse]

    @classmethod
    def from_detail(cls, detail: PurchaseOrderDetail) -> "PurchaseOrderDetailResponse":
        base = PurchaseOrderResponse.from_model(detail.order)
        return cls(
            **base.model_dump(),
            items=[PurchaseItemResponse.from_model(item) for item in detail.items],
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_item_input(payload: PurchaseItemInputRequest) -> PurchaseItemInput:
    return PurchaseItemInput(
        ingredient_id=payload.ingredient_id,
        cantidad_pedida=payload.cantidad_pedida,
        costo_unitario_estimado=payload.costo_unitario_estimado,
    )


@router.get("", response_model=Page[PurchaseOrderResponse])
async def list_purchase_orders(
    location_id: uuid.UUID | None = Query(default=None),
    estado: str | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("purchase_orders.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[PurchaseOrderResponse]:
    orders, total = await use_cases.list_purchase_orders(
        session,
        auth,
        location_id=location_id,
        estado=estado,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page(items=[PurchaseOrderResponse.from_model(o) for o in orders], total=total)


@router.get("/{purchase_order_id}", response_model=PurchaseOrderDetailResponse)
async def get_purchase_order(
    purchase_order_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("purchase_orders.view")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderDetailResponse:
    detail = await use_cases.get_purchase_order_detail(session, auth, purchase_order_id)
    return PurchaseOrderDetailResponse.from_detail(detail)


@router.post("", response_model=PurchaseOrderDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_purchase_order(
    payload: PurchaseOrderCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("purchase_orders.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderDetailResponse:
    data = CreatePurchaseOrderInput(
        location_id=payload.location_id,
        supplier_id=payload.supplier_id,
        fecha=payload.fecha,
        items=[_to_item_input(item) for item in payload.items],
    )
    detail = await use_cases.create_purchase_order(session, auth, data, ip=_client_ip(request))
    return PurchaseOrderDetailResponse.from_detail(detail)


@router.patch("/{purchase_order_id}", response_model=PurchaseOrderDetailResponse)
async def update_purchase_order(
    purchase_order_id: uuid.UUID,
    payload: PurchaseOrderUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("purchase_orders.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderDetailResponse:
    data = UpdatePurchaseOrderInput(
        supplier_id=payload.supplier_id,
        fecha=payload.fecha,
        items=[_to_item_input(item) for item in payload.items] if payload.items is not None else None,
    )
    detail = await use_cases.update_purchase_order(
        session, auth, purchase_order_id, data, ip=_client_ip(request)
    )
    return PurchaseOrderDetailResponse.from_detail(detail)


@router.post("/{purchase_order_id}/send", response_model=PurchaseOrderDetailResponse)
async def send_purchase_order(
    purchase_order_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("purchase_orders.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderDetailResponse:
    detail = await use_cases.send_purchase_order(
        session, auth, purchase_order_id, ip=_client_ip(request)
    )
    return PurchaseOrderDetailResponse.from_detail(detail)


@router.post("/{purchase_order_id}/cancel", response_model=PurchaseOrderDetailResponse)
async def cancel_purchase_order(
    purchase_order_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("purchase_orders.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseOrderDetailResponse:
    detail = await use_cases.cancel_purchase_order(
        session, auth, purchase_order_id, ip=_client_ip(request)
    )
    return PurchaseOrderDetailResponse.from_detail(detail)
