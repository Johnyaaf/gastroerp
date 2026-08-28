"""
Endpoints de órdenes e ítems de orden (06_MODULE_02_SPEC.md §H). Incremento 3
del Módulo 02: anulación completa de orden — cierra el backend del módulo.

`PaymentResponse` vive acá (no en `api/v1/payments.py`) aunque sea un
concepto de Caja/Módulo 03: `OrderDetailResponse.payments` (gap real
encontrado al cerrar el Incremento 3 del Módulo 03, 08_MODULE_03_CAJA_SPEC.md
v1.5 §H) la necesita, y `api/v1/payments.py` ya importa `OrderDetailResponse`
desde este archivo — definirla también acá y que `payments.py` la importe
de vuelta evita un import circular entre ambos routers.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.orders import use_cases
from gastroerp.application.orders.dto import (
    CancelOrderInput,
    CancelOrderItemInput,
    CreateOrderInput,
    CreateOrderItemInput,
)
from gastroerp.application.orders.use_cases import OrderDetail, OrderItemModifierDetail
from gastroerp.core.security import require_any_permission, require_permission
from gastroerp.domain.cash.models import Payment
from gastroerp.domain.orders.models import Order, OrderItem
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/orders", tags=["orders"])


class OrderItemCreateRequest(BaseModel):
    client_request_id: uuid.UUID
    product_id: uuid.UUID
    cantidad: Decimal = Field(gt=0)
    product_variant_id: uuid.UUID | None = None
    comentario: str | None = None
    modifier_ids: list[uuid.UUID] = Field(default_factory=list)


class OrderCreateRequest(BaseModel):
    client_request_id: uuid.UUID
    location_id: uuid.UUID
    tipo: Literal["mesa", "mostrador"]
    table_id: uuid.UUID | None = None
    items: list[OrderItemCreateRequest] = Field(default_factory=list)


class OrderItemCancelRequest(BaseModel):
    cancellation_reason_id: uuid.UUID
    cancelacion_detalle: str | None = None
    # Obligatorio solo si el ítem ya consumió inventario (10_MODULE_04_SPEC.md
    # v1.3 §E.3) — validado en application/orders/use_cases.py::cancel_item.
    inventory_disposition: Literal["merma", "devolucion_venta"] | None = None


class OrderCancelRequest(BaseModel):
    cancellation_reason_id: uuid.UUID
    cancelacion_detalle: str | None = None


class KitchenStatusUpdateRequest(BaseModel):
    estado: Literal["en_preparacion", "listo"]


class OrderItemModifierResponse(BaseModel):
    modifier_id: uuid.UUID
    precio_adicional: Decimal

    @classmethod
    def from_detail(cls, detail: OrderItemModifierDetail) -> "OrderItemModifierResponse":
        return cls(modifier_id=detail.modifier_id, precio_adicional=detail.precio_adicional)


class OrderItemResponse(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    product_id: uuid.UUID
    product_variant_id: uuid.UUID | None
    cantidad: Decimal
    precio_unitario: Decimal
    estado: str
    recipe_id: uuid.UUID | None
    cancellation_reason_id: uuid.UUID | None
    cancelacion_detalle: str | None
    comentario: str | None
    modifiers: list[OrderItemModifierResponse]
    enviado_a_cocina_en: datetime | None
    en_preparacion_en: datetime | None
    listo_en: datetime | None
    entregado_en: datetime | None
    cancelado_en: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(
        cls, item: OrderItem, modifiers: list[OrderItemModifierDetail]
    ) -> "OrderItemResponse":
        return cls(
            id=item.id,
            order_id=item.order_id,
            product_id=item.product_id,
            product_variant_id=item.product_variant_id,
            cantidad=item.cantidad,
            precio_unitario=item.precio_unitario,
            estado=item.estado,
            recipe_id=item.recipe_id,
            cancellation_reason_id=item.cancellation_reason_id,
            cancelacion_detalle=item.cancelacion_detalle,
            comentario=item.comentario,
            modifiers=[OrderItemModifierResponse.from_detail(m) for m in modifiers],
            enviado_a_cocina_en=item.enviado_a_cocina_en,
            en_preparacion_en=item.en_preparacion_en,
            listo_en=item.listo_en,
            entregado_en=item.entregado_en,
            cancelado_en=item.cancelado_en,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )


class OrderResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    location_id: uuid.UUID
    table_id: uuid.UUID | None
    tipo: str
    numero_diario: int
    estado_servicio: str
    usuario_id: uuid.UUID
    total: Decimal
    descuento_total: Decimal
    propina_total: Decimal
    cancellation_reason_id: uuid.UUID | None
    cancelacion_detalle: str | None
    anulada_en: datetime | None
    anulada_por: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, order: Order) -> "OrderResponse":
        return cls(
            id=order.id,
            company_id=order.company_id,
            location_id=order.location_id,
            table_id=order.table_id,
            tipo=order.tipo,
            numero_diario=order.numero_diario,
            estado_servicio=order.estado_servicio,
            usuario_id=order.usuario_id,
            total=order.total,
            descuento_total=order.descuento_total,
            propina_total=order.propina_total,
            cancellation_reason_id=order.cancellation_reason_id,
            cancelacion_detalle=order.cancelacion_detalle,
            anulada_en=order.anulada_en,
            anulada_por=order.anulada_por,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )


class PaymentResponse(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    cash_session_id: uuid.UUID
    payment_method_id: uuid.UUID
    pos_terminal_id: uuid.UUID | None
    usuario_id: uuid.UUID
    monto: Decimal
    monto_recibido: Decimal | None
    vuelto: Decimal | None
    propina: Decimal
    numero_operacion: str | None
    codigo_autorizacion: str | None
    referencia_transferencia: str | None
    cancellation_reason_id: uuid.UUID | None
    cancelacion_detalle: str | None
    anulado: bool
    anulado_en: datetime | None
    anulado_por: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, payment: Payment) -> "PaymentResponse":
        return cls(
            id=payment.id,
            order_id=payment.order_id,
            cash_session_id=payment.cash_session_id,
            payment_method_id=payment.payment_method_id,
            pos_terminal_id=payment.pos_terminal_id,
            usuario_id=payment.usuario_id,
            monto=payment.monto,
            monto_recibido=payment.monto_recibido,
            vuelto=payment.vuelto,
            propina=payment.propina,
            numero_operacion=payment.numero_operacion,
            codigo_autorizacion=payment.codigo_autorizacion,
            referencia_transferencia=payment.referencia_transferencia,
            cancellation_reason_id=payment.cancellation_reason_id,
            cancelacion_detalle=payment.cancelacion_detalle,
            anulado=payment.anulado,
            anulado_en=payment.anulado_en,
            anulado_por=payment.anulado_por,
            created_at=payment.created_at,
            updated_at=payment.updated_at,
        )


class OrderDetailResponse(OrderResponse):
    items: list[OrderItemResponse]
    # 08_MODULE_03_CAJA_SPEC.md v1.5 §H: siempre presente, lista vacía si no
    # hay pagos, nunca omitido — mismo criterio que `items`.
    payments: list[PaymentResponse]

    @classmethod
    def from_detail(cls, detail: OrderDetail) -> "OrderDetailResponse":
        base = OrderResponse.from_model(detail.order)
        return cls(
            **base.model_dump(),
            items=[
                OrderItemResponse.from_model(item, detail.modifiers_by_item.get(item.id, []))
                for item in detail.items
            ],
            payments=[PaymentResponse.from_model(payment) for payment in detail.payments],
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_item_input(payload: OrderItemCreateRequest) -> CreateOrderItemInput:
    return CreateOrderItemInput(
        client_request_id=payload.client_request_id,
        product_id=payload.product_id,
        cantidad=payload.cantidad,
        product_variant_id=payload.product_variant_id,
        comentario=payload.comentario,
        modifier_ids=tuple(payload.modifier_ids),
    )


@router.post("", response_model=OrderDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("orders.create")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderDetailResponse:
    data = CreateOrderInput(
        client_request_id=payload.client_request_id,
        location_id=payload.location_id,
        tipo=payload.tipo,
        table_id=payload.table_id,
        items=tuple(_to_item_input(item) for item in payload.items),
    )
    order = await use_cases.create_order(session, auth, data, ip=_client_ip(request))
    detail = await use_cases.get_order_detail(session, auth, order.id)
    return OrderDetailResponse.from_detail(detail)


@router.get("", response_model=Page[OrderResponse])
async def list_orders(
    estado: str | None = Query(default=None),
    location_id: uuid.UUID | None = Query(default=None),
    table_id: uuid.UUID | None = Query(default=None),
    fecha: date | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("orders.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[OrderResponse]:
    orders, total = await use_cases.list_orders(
        session,
        auth,
        estado=estado,
        location_id=location_id,
        table_id=table_id,
        fecha=fecha,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page(items=[OrderResponse.from_model(o) for o in orders], total=total)


@router.get("/{order_id}", response_model=OrderDetailResponse)
async def get_order(
    order_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("orders.view")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderDetailResponse:
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderDetailResponse.from_detail(detail)


@router.post(
    "/{order_id}/items", response_model=OrderItemResponse, status_code=status.HTTP_201_CREATED
)
async def add_item(
    order_id: uuid.UUID,
    payload: OrderItemCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("order_items.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderItemResponse:
    data = _to_item_input(payload)
    item = await use_cases.add_item(session, auth, order_id, data, ip=_client_ip(request))
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderItemResponse.from_model(item, detail.modifiers_by_item.get(item.id, []))


@router.post("/{order_id}/items/{item_id}/send-to-kitchen", response_model=OrderItemResponse)
async def send_to_kitchen(
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("order_items.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderItemResponse:
    item = await use_cases.send_to_kitchen(session, auth, order_id, item_id, ip=_client_ip(request))
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderItemResponse.from_model(item, detail.modifiers_by_item.get(item.id, []))


@router.patch("/{order_id}/items/{item_id}/kitchen-status", response_model=OrderItemResponse)
async def update_kitchen_status(
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: KitchenStatusUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("order_items.update_kitchen_status")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderItemResponse:
    item = await use_cases.update_kitchen_status(
        session, auth, order_id, item_id, payload.estado, ip=_client_ip(request)
    )
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderItemResponse.from_model(item, detail.modifiers_by_item.get(item.id, []))


@router.post("/{order_id}/items/{item_id}/deliver", response_model=OrderItemResponse)
async def deliver_item(
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("order_items.deliver")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderItemResponse:
    item = await use_cases.deliver_item(session, auth, order_id, item_id, ip=_client_ip(request))
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderItemResponse.from_model(item, detail.modifiers_by_item.get(item.id, []))


@router.post("/{order_id}/items/{item_id}/cancel", response_model=OrderItemResponse)
async def cancel_item(
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: OrderItemCancelRequest,
    request: Request,
    auth: AuthContext = Depends(
        require_any_permission("order_items.manage", "order_items.cancel_in_progress")
    ),
    session: AsyncSession = Depends(get_db_session),
) -> OrderItemResponse:
    data = CancelOrderItemInput(
        cancellation_reason_id=payload.cancellation_reason_id,
        cancelacion_detalle=payload.cancelacion_detalle,
        inventory_disposition=payload.inventory_disposition,
    )
    item = await use_cases.cancel_item(session, auth, order_id, item_id, data, ip=_client_ip(request))
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderItemResponse.from_model(item, detail.modifiers_by_item.get(item.id, []))


@router.post("/{order_id}/cancel", response_model=OrderDetailResponse)
async def cancel_order(
    order_id: uuid.UUID,
    payload: OrderCancelRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("orders.cancel")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderDetailResponse:
    data = CancelOrderInput(
        cancellation_reason_id=payload.cancellation_reason_id,
        cancelacion_detalle=payload.cancelacion_detalle,
    )
    await use_cases.cancel_order(session, auth, order_id, data, ip=_client_ip(request))
    detail = await use_cases.get_order_detail(session, auth, order_id)
    return OrderDetailResponse.from_detail(detail)
