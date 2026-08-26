"""
Casos de uso de pagos y cierre de orden — 08_MODULE_03_CAJA_SPEC.md §F, §J.
Registrar un pago contra una orden `servida` (vuelto calculado server-side,
§F.4), cerrar la orden con cuadre exacto obligatorio (§F.2), y anular un
pago (`void_payment`, Incremento 3, §F.5) — con reversión automática
`cerrada -> servida` cuando corresponde.

`propina` (§F.4b, gap real cerrado antes del frontend de Caja): campo
independiente en `payments`, nunca participa de `monto`/`vuelto`/saldo
pendiente/cuadre de la orden ni del arqueo de caja (`efectivo_esperado`
sigue sumando solo `payments.monto` en efectivo — decisión explícita del
Product Owner: la propina no es responsabilidad del cajón). Se recalcula
`orders.propina_total` en `register_payment`/`void_payment`, mismo patrón
que `_recalculate_total` de Módulo 02.

Concurrencia: las tres operaciones toman `SELECT ... FOR UPDATE` sobre la
fila de la orden ANTES de decidir — mismo principio ya usado en
`application/orders/use_cases.py` (`_recalculate_total`, `add_item`, y
ahora también `cancel_order`, corregido en este incremento) y en
`application/cash/use_cases.py::open_cash_session`. Esto serializa:
  - dos cierres simultáneos de la MISMA orden (uno gana y comitea primero;
    el otro, al desbloquear, ve `estado_servicio` ya en `cerrada` y recibe
    409 — nunca un doble cierre).
  - un pago concurrente con una anulación de orden (`cancel_order`,
    Módulo 02) — cualquiera que gane el lock primero decide el estado que
    el otro observa al desbloquear; el gap documentado en el informe del
    incremento anterior (pago que gana la carrera y la orden igual se
    anula) queda CERRADO en este incremento: `cancel_order` ahora también
    toma este lock y rechaza (422, §F.5b) si observa algún pago activo.
  - una anulación de pago concurrente con el cierre de la MISMA orden
    (`void_payment` vs `close_order`) — el que gane el lock primero decide
    el `estado_servicio`/cuadre que el otro observa al desbloquear.
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cash.dto import RegisterPaymentInput, VoidPaymentInput
from gastroerp.application.cash.shared import (
    get_cash_session_or_404,
    get_order_or_404,
    write_cash_audit,
)
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.cash.calculations import calculate_payment_amounts, calculate_saldo_pendiente
from gastroerp.domain.cash.models import CashRegister, Payment
from gastroerp.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.orders.models import Order
from gastroerp.domain.payment_methods.models import PaymentMethod, PosTerminal
from gastroerp.domain.tables.models import Table


async def _saldo_pendiente(session: AsyncSession, order: Order) -> Decimal:
    stmt = select(func.coalesce(func.sum(Payment.monto), 0)).where(
        Payment.order_id == order.id, Payment.anulado.is_(False)
    )
    total_pagado = (await session.execute(stmt)).scalar_one()
    return calculate_saldo_pendiente(total=order.total, total_pagado=total_pagado)


async def _recalculate_propina_total(session: AsyncSession, order: Order) -> None:
    """§F.4b: `orders.propina_total` es la sumatoria de `payments.propina`
    de los pagos activos (`anulado = false`) de la orden — mismo patrón de
    "recalcular sobre la fila ya bloqueada" que `_recalculate_total` usa en
    Módulo 02 para `orders.total`. Se llama tras insertar o anular un pago;
    nunca participa del cuadre (`_saldo_pendiente` sigue sin tocarla)."""
    stmt = select(func.coalesce(func.sum(Payment.propina), 0)).where(
        Payment.order_id == order.id, Payment.anulado.is_(False)
    )
    order.propina_total = (await session.execute(stmt)).scalar_one()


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
    if data.propina < 0:
        raise ValidationError("La propina no puede ser negativa")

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
        propina=data.propina,
        numero_operacion=data.numero_operacion,
        codigo_autorizacion=data.codigo_autorizacion,
        referencia_transferencia=data.referencia_transferencia,
        anulado=False,
    )
    session.add(payment)
    await session.flush()

    await _recalculate_propina_total(session, locked_order)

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


async def void_payment(
    session: AsyncSession,
    actor: AuthContext,
    order_id: uuid.UUID,
    payment_id: uuid.UUID,
    data: VoidPaymentInput,
    ip: str | None = None,
) -> Payment:
    """
    Anulación de pago, escalada por severidad (§F.5): si la orden todavía
    está `servida`, alcanza con `payments.void` (GERENTE/ADMIN). Si la
    orden ya está `cerrada`, exige `payments.void_after_close` (exclusivo
    ADMIN) y revierte `estado_servicio` a `servida` en la MISMA transacción
    — nunca queda una orden `cerrada` con un cuadre roto.

    El permiso exacto requerido depende del estado ACTUAL de la orden, que
    solo este caso de uso conoce (mismo criterio que
    `application/orders/use_cases.py::cancel_item` con
    `order_items.manage` vs `order_items.cancel_in_progress`) — la capa API
    solo filtra con `require_any_permission("payments.void",
    "payments.void_after_close")` a quien no tiene NINGUNO de los dos.

    Bloquea la orden ANTES de leer su `estado_servicio` para decidir el
    permiso: esto es lo que hace que la distinción `servida`/`cerrada` sea
    segura bajo concurrencia real frente a `close_order` (que toma el mismo
    lock) — ver el test de concurrencia dedicado.
    """
    order = await get_order_or_404(session, actor, order_id)

    locked_order = (
        await session.execute(select(Order).where(Order.id == order.id).with_for_update())
    ).scalar_one()

    payment = await session.get(Payment, payment_id)
    if payment is None or payment.order_id != locked_order.id:
        raise NotFoundError("Pago no encontrado")
    if payment.anulado:
        raise ValidationError("El pago ya está anulado")

    reason = await session.get(CancellationReason, data.cancellation_reason_id)
    if reason is None:
        raise NotFoundError("Motivo de cancelación no encontrado")

    order_was_cerrada = locked_order.estado_servicio == "cerrada"
    required_permission = "payments.void_after_close" if order_was_cerrada else "payments.void"
    if not actor.has_permission(required_permission):
        raise ForbiddenError("No tiene permiso para anular este pago")

    payment.anulado = True
    payment.anulado_en = func.now()
    payment.anulado_por = actor.user_id
    payment.cancellation_reason_id = reason.id
    payment.cancelacion_detalle = data.cancelacion_detalle

    if order_was_cerrada:
        locked_order.estado_servicio = "servida"

    await _recalculate_propina_total(session, locked_order)

    await write_cash_audit(
        session,
        actor,
        accion="payment.void_after_close" if order_was_cerrada else "payment.void",
        modulo="caja.payments",
        entidad="payment",
        entidad_id=payment.id,
        valor_anterior={"anulado": False},
        valor_nuevo={
            "anulado": True,
            "cancellation_reason_id": str(reason.id),
            "cancelacion_detalle": data.cancelacion_detalle,
            "order_reabierta_a_servida": order_was_cerrada,
        },
        ip=ip,
    )
    await session.commit()
    await session.refresh(payment)
    return payment
