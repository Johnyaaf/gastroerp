"""
Casos de uso de pagos y cierre de orden — 08_MODULE_03_CAJA_SPEC.md §F, §J.
Resto del Incremento 2 del Módulo 03 (`payments.create`, `orders.close`):
registrar un pago contra una orden `servida` (vuelto calculado server-side,
§F.4) y cerrar la orden con cuadre exacto obligatorio (§F.2). Anulación de
pago (`payments.void`/`.void_after_close`) es Incremento 3, no vive acá.

Concurrencia: ambas operaciones toman `SELECT ... FOR UPDATE` sobre la fila
de la orden ANTES de decidir — mismo principio ya usado en
`application/orders/use_cases.py` (`_recalculate_total`, `add_item`) y en
`application/cash/use_cases.py::open_cash_session`. Esto serializa:
  - dos cierres simultáneos de la MISMA orden (uno gana y comitea primero;
    el otro, al desbloquear, ve `estado_servicio` ya en `cerrada` y recibe
    409 — nunca un doble cierre).
  - un pago concurrente con una anulación de orden (`cancel_order`,
    Módulo 02, que también toma el lock de fila vía su `UPDATE`
    condicional) — cualquiera que gane el lock primero decide el estado
    que el otro observa al desbloquear; si `cancel_order` gana, el pago ve
    la orden ya `anulada` y se rechaza (§J: "cobrar una orden anulada... no
    existe ningún camino"). Ver el informe de entrega sobre el caso NO
    cubierto (pago que gana la carrera y luego la orden igual se anula).
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cash.dto import RegisterPaymentInput
from gastroerp.application.cash.shared import (
    get_cash_session_or_404,
    get_order_or_404,
    write_cash_audit,
)
from gastroerp.domain.cash.calculations import calculate_payment_amounts, calculate_saldo_pendiente
from gastroerp.domain.cash.models import CashRegister, Payment
from gastroerp.domain.errors import ConflictError, NotFoundError, ValidationError
from gastroerp.domain.orders.models import Order
from gastroerp.domain.payment_methods.models import PaymentMethod, PosTerminal
from gastroerp.domain.tables.models import Table


async def _saldo_pendiente(session: AsyncSession, order: Order) -> Decimal:
    stmt = select(func.coalesce(func.sum(Payment.monto), 0)).where(
        Payment.order_id == order.id, Payment.anulado.is_(False)
    )
    total_pagado = (await session.execute(stmt)).scalar_one()
    return calculate_saldo_pendiente(total=order.total, total_pagado=total_pagado)


async def register_payment(
    session: AsyncSession,
    actor: AuthContext,
    order_id: uuid.UUID,
    data: RegisterPaymentInput,
    ip: str | None = None,
) -> Payment:
    order = await get_order_or_404(session, actor, order_id)

    # Bloquea la orden ANTES de decidir — ver docstring del módulo.
    locked_order = (
        await session.execute(select(Order).where(Order.id == order.id).with_for_update())
    ).scalar_one()
    if locked_order.estado_servicio != "servida":
        raise ValidationError("Solo se puede registrar un pago sobre una orden servida")

    cash_session = await get_cash_session_or_404(session, actor, data.cash_session_id)
    if cash_session.estado != "abierta":
        raise ValidationError("El turno de caja no está abierto")

    register = await session.get(CashRegister, cash_session.cash_register_id)
    if register is None or register.location_id != locked_order.location_id:
        raise ValidationError("La caja no pertenece al local de la orden")

    payment_method = await session.get(PaymentMethod, data.payment_method_id)
    if payment_method is None or payment_method.company_id != actor.company_id:
        raise NotFoundError("Medio de pago no encontrado")

    if data.pos_terminal_id is not None:
        terminal = await session.get(PosTerminal, data.pos_terminal_id)
        if terminal is None or terminal.location_id != locked_order.location_id:
            raise NotFoundError("Terminal de cobro no encontrada")

    if data.monto_recibido <= 0:
        raise ValidationError("El monto recibido debe ser mayor a 0")

    saldo_pendiente = await _saldo_pendiente(session, locked_order)
    if saldo_pendiente <= 0:
        raise ValidationError("La orden ya está totalmente pagada")

    # §F.4: en efectivo el monto se capa al saldo pendiente (el excedente es
    # vuelto); en cualquier otro medio, exceder el saldo pendiente se
    # rechaza directo (§J) — no existe "vuelto" fuera de efectivo.
    es_efectivo = payment_method.tipo == "efectivo"
    if not es_efectivo and data.monto_recibido > saldo_pendiente:
        raise ValidationError(
            f"El monto excede el saldo pendiente de la orden (${saldo_pendiente})"
        )
    monto, vuelto = calculate_payment_amounts(
        es_efectivo=es_efectivo, monto_recibido=data.monto_recibido, saldo_pendiente=saldo_pendiente
    )

    payment = Payment(
        id=uuid.uuid4(),
        order_id=locked_order.id,
        cash_session_id=cash_session.id,
        payment_method_id=payment_method.id,
        pos_terminal_id=data.pos_terminal_id,
        usuario_id=actor.user_id,
        monto=monto,
        monto_recibido=data.monto_recibido,
        vuelto=vuelto,
        numero_operacion=data.numero_operacion,
        codigo_autorizacion=data.codigo_autorizacion,
        referencia_transferencia=data.referencia_transferencia,
        anulado=False,
    )
    session.add(payment)
    await session.flush()

    # ocupada -> en_pago al registrar el PRIMER pago (§E). UPDATE
    # condicional idempotente: en pagos parciales posteriores el WHERE ya
    # no matchea (la mesa ya está en_pago), no hace falta pre-chequear "es
    # el primero" con una consulta aparte.
    if locked_order.table_id is not None:
        await session.execute(
            update(Table)
            .where(Table.id == locked_order.table_id, Table.estado == "ocupada")
            .values(estado="en_pago")
        )

    # Sin auditoría de evento separado (§I): "el propio registro del pago,
    # con usuario_id obligatorio, ya es su historial".
    await session.commit()
    await session.refresh(payment)
    return payment


async def close_order(
    session: AsyncSession, actor: AuthContext, order_id: uuid.UUID, ip: str | None = None
) -> Order:
    order = await get_order_or_404(session, actor, order_id)

    locked_order = (
        await session.execute(select(Order).where(Order.id == order.id).with_for_update())
    ).scalar_one()

    if locked_order.estado_servicio != "servida":
        raise ConflictError("La orden no está en un estado que permita cerrarla")

    saldo_pendiente = await _saldo_pendiente(session, locked_order)
    if saldo_pendiente > 0:
        raise ValidationError(f"Faltan ${saldo_pendiente} para cuadrar el total de la orden")
    if saldo_pendiente < 0:
        raise ValidationError(
            f"Hay un excedente de ${-saldo_pendiente} sobre el total de la orden"
        )

    observed_estado = locked_order.estado_servicio
    locked_order.estado_servicio = "cerrada"

    if locked_order.table_id is not None:
        await session.execute(
            update(Table).where(Table.id == locked_order.table_id).values(estado="libre")
        )

    await write_cash_audit(
        session,
        actor,
        accion="order.close",
        modulo="caja.payments",
        entidad="order",
        entidad_id=locked_order.id,
        valor_anterior={"estado_servicio": observed_estado},
        valor_nuevo={"estado_servicio": "cerrada"},
        ip=ip,
    )
    await session.commit()
    return locked_order
