"""Endpoints de recepción de compras y devolución a proveedor
(12_MODULE_05_SPEC.md v1.2 §D, §H, Incrementos 2-3). Location-scoped,
mismo patrón de detalle con ítems anidados que `api/v1/purchase_orders.py`.
Sin `PATCH` ni acciones de transición sobre `purchases`: una recepción
registrada es insert-only (§F.6) — se corrige con la devolución
(`purchases.return`, acción sensible, siempre auditada)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.pagination import Page, PaginationParams, pagination_params
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.purchases import use_cases
from gastroerp.application.purchases.dto import (
    CreatePurchaseInput,
    PurchaseReceiptItemInput,
    ReturnReceiptItemInput,
)
from gastroerp.application.purchases.use_cases import PurchaseDetail
from gastroerp.core.security import require_permission
from gastroerp.domain.purchases.models import Purchase, PurchaseReceiptItem
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/purchases", tags=["purchases"])


class PurchaseReceiptItemInputRequest(BaseModel):
    ingredient_id: uuid.UUID
    cantidad_recibida: Decimal = Field(gt=0)
    costo_unitario_real: Decimal = Field(ge=0)


class ReturnReceiptItemRequest(BaseModel):
    cantidad_devuelta: Decimal = Field(gt=0)
    # §F.4: texto libre, no el catálogo de cancellation_reasons — obligatorio,
    # única justificación registrada de una acción sensible siempre auditada.
    motivo: str = Field(min_length=1)


class PurchaseCreateRequest(BaseModel):
    location_id: uuid.UUID
    supplier_id: uuid.UUID
    fecha: date
    purchase_order_id: uuid.UUID | None = None
    numero_documento: str | None = Field(default=None, max_length=100)
    items: list[PurchaseReceiptItemInputRequest] = Field(default_factory=list)


class PurchaseReceiptItemResponse(BaseModel):
    id: uuid.UUID
    purchase_id: uuid.UUID
    ingredient_id: uuid.UUID
    cantidad_recibida: Decimal
    costo_unitario_real: Decimal
    cantidad_devuelta: Decimal

    @classmethod
    def from_model(cls, item: PurchaseReceiptItem) -> "PurchaseReceiptItemResponse":
        return cls(
            id=item.id,
            purchase_id=item.purchase_id,
            ingredient_id=item.ingredient_id,
            cantidad_recibida=item.cantidad_recibida,
            costo_unitario_real=item.costo_unitario_real,
            cantidad_devuelta=item.cantidad_devuelta,
        )


class PurchaseResponse(BaseModel):
    id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    company_id: uuid.UUID
    location_id: uuid.UUID
    supplier_id: uuid.UUID
    usuario_id: uuid.UUID
    fecha: date
    numero_documento: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, purchase: Purchase) -> "PurchaseResponse":
        return cls(
            id=purchase.id,
            purchase_order_id=purchase.purchase_order_id,
            company_id=purchase.company_id,
            location_id=purchase.location_id,
            supplier_id=purchase.supplier_id,
            usuario_id=purchase.usuario_id,
            fecha=purchase.fecha,
            numero_documento=purchase.numero_documento,
            created_at=purchase.created_at,
            updated_at=purchase.updated_at,
        )


class PurchaseDetailResponse(PurchaseResponse):
    items: list[PurchaseReceiptItemResponse]

    @classmethod
    def from_detail(cls, detail: PurchaseDetail) -> "PurchaseDetailResponse":
        base = PurchaseResponse.from_model(detail.purchase)
        return cls(
            **base.model_dump(),
            items=[PurchaseReceiptItemResponse.from_model(item) for item in detail.items],
        )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_item_input(payload: PurchaseReceiptItemInputRequest) -> PurchaseReceiptItemInput:
    return PurchaseReceiptItemInput(
        ingredient_id=payload.ingredient_id,
        cantidad_recibida=payload.cantidad_recibida,
        costo_unitario_real=payload.costo_unitario_real,
    )


@router.get("", response_model=Page[PurchaseResponse])
async def list_purchases(
    location_id: uuid.UUID | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    purchase_order_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("purchases.view")),
    pagination: PaginationParams = Depends(pagination_params),
    session: AsyncSession = Depends(get_db_session),
) -> Page[PurchaseResponse]:
    purchases, total = await use_cases.list_purchases(
        session,
        auth,
        location_id=location_id,
        supplier_id=supplier_id,
        purchase_order_id=purchase_order_id,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page(items=[PurchaseResponse.from_model(p) for p in purchases], total=total)


@router.get("/{purchase_id}", response_model=PurchaseDetailResponse)
async def get_purchase(
    purchase_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("purchases.view")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseDetailResponse:
    detail = await use_cases.get_purchase_detail(session, auth, purchase_id)
    return PurchaseDetailResponse.from_detail(detail)


@router.post("", response_model=PurchaseDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_purchase(
    payload: PurchaseCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("purchases.manage")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseDetailResponse:
    data = CreatePurchaseInput(
        location_id=payload.location_id,
        supplier_id=payload.supplier_id,
        fecha=payload.fecha,
        purchase_order_id=payload.purchase_order_id,
        numero_documento=payload.numero_documento,
        items=[_to_item_input(item) for item in payload.items],
    )
    detail = await use_cases.create_purchase(session, auth, data, ip=_client_ip(request))
    return PurchaseDetailResponse.from_detail(detail)


@router.post(
    "/{purchase_id}/receipt-items/{receipt_item_id}/return",
    response_model=PurchaseReceiptItemResponse,
)
async def return_receipt_item(
    purchase_id: uuid.UUID,
    receipt_item_id: uuid.UUID,
    payload: ReturnReceiptItemRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("purchases.return")),
    session: AsyncSession = Depends(get_db_session),
) -> PurchaseReceiptItemResponse:
    data = ReturnReceiptItemInput(
        cantidad_devuelta=payload.cantidad_devuelta, motivo=payload.motivo
    )
    receipt_item = await use_cases.return_receipt_item(
        session, auth, purchase_id, receipt_item_id, data, ip=_client_ip(request)
    )
    return PurchaseReceiptItemResponse.from_model(receipt_item)
