"""
Endpoints de pagos y cierre de orden (08_MODULE_03_CAJA_SPEC.md §H):
`payments.create`, `orders.close`, y la anulación de pago del Incremento 3
(`payments.void`/`.void_after_close`, resuelto dinámicamente en el caso de
uso según el estado real de la orden). Router separado que comparte el
prefijo `/orders` con `api/v1/orders.py` (Módulo 02) — son acciones de
Caja (Módulo 03) sobre el recurso orden, no se mezclan en el archivo de
Módulo 02. FastAPI resuelve rutas por path+método, no por "dueño" del
router, así que coexisten sin conflicto.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.api.v1.orders import OrderDetailResponse
from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cash import payments as payment_use_cases
from gastroerp.application.cash.dto import RegisterPaymentInput, VoidPaymentInput
from gastroerp.application.orders import use_cases as order_use_cases
from gastroerp.core.security import require_any_permission, require_permission
from gastroerp.domain.cash.models import Payment
from gastroerp.infrastructure.db.session import get_db_session

router = APIRouter(prefix="/orders", tags=["payments"])


class PaymentCreateRequest(BaseModel):
    cash_session_id: uuid.UUID
    payment_method_id: uuid.UUID
    monto_recibido: Decimal = Field(gt=0)
    pos_terminal_id: uuid.UUID | None = None
    numero_operacion: str | None = None
    codigo_autorizacion: str | None = None
    referencia_transferencia: str | None = None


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


class PaymentVoidRequest(BaseModel):
    cancellation_reason_id: uuid.UUID
    cancelacion_detalle: str | None = None


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post(
    "/{order_id}/payments", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED
)
async def register_payment(
    order_id: uuid.UUID,
    payload: PaymentCreateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("payments.create")),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentResponse:
    data = RegisterPaymentInput(
        cash_session_id=payload.cash_session_id,
        payment_method_id=payload.payment_method_id,
        monto_recibido=payload.monto_recibido,
        pos_terminal_id=payload.pos_terminal_id,
        numero_operacion=payload.numero_operacion,
        codigo_autorizacion=payload.codigo_autorizacion,
        referencia_transferencia=payload.referencia_transferencia,
    )
    payment = await payment_use_cases.register_payment(
        session, auth, order_id, data, ip=_client_ip(request)
    )
    return PaymentResponse.from_model(payment)


@router.post("/{order_id}/payments/{payment_id}/void", response_model=PaymentResponse)
async def void_payment(
    order_id: uuid.UUID,
    payment_id: uuid.UUID,
    payload: PaymentVoidRequest,
    request: Request,
    auth: AuthContext = Depends(require_any_permission("payments.void", "payments.void_after_close")),
    session: AsyncSession = Depends(get_db_session),
) -> PaymentResponse:
    data = VoidPaymentInput(
        cancellation_reason_id=payload.cancellation_reason_id,
        cancelacion_detalle=payload.cancelacion_detalle,
    )
    payment = await payment_use_cases.void_payment(
        session, auth, order_id, payment_id, data, ip=_client_ip(request)
    )
    return PaymentResponse.from_model(payment)


@router.post("/{order_id}/close", response_model=OrderDetailResponse)
async def close_order(
    order_id: uuid.UUID,
    request: Request,
    auth: AuthContext = Depends(require_permission("orders.close")),
    session: AsyncSession = Depends(get_db_session),
) -> OrderDetailResponse:
    await payment_use_cases.close_order(session, auth, order_id, ip=_client_ip(request))
    detail = await order_use_cases.get_order_detail(session, auth, order_id)
    return OrderDetailResponse.from_detail(detail)
