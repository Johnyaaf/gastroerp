"""
Tests de aplicación de pagos y cierre de orden (08_MODULE_03_CAJA_SPEC.md
§L "Aplicación"): caso feliz + violaciones de cada regla de §F, contra
PostgreSQL real. Llaman directamente a `application/cash/payments.py`, sin
pasar por HTTP — mismo criterio que `tests/application/test_cash_use_cases.py`.
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.cash import payments as payment_use_cases
from gastroerp.application.cash import use_cases as cash_use_cases
from gastroerp.application.cash.dto import (
    CloseCashSessionInput,
    OpenCashSessionInput,
    RegisterPaymentInput,
    VoidPaymentInput,
)
from gastroerp.application.orders import use_cases as order_use_cases
from gastroerp.application.orders.dto import CancelOrderInput, CreateOrderInput, CreateOrderItemInput
from gastroerp.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from tests.conftest import (
    get_cancellation_reason,
    make_cash_register,
    make_category,
    make_company,
    make_location,
    make_payment_method,
    make_product,
    make_table,
    make_user,
    seed_company,
    seed_global_catalogs,
)


async def _servida_order_with_open_session(
    session: AsyncSession,
    *,
    precio_venta: Decimal = Decimal("10000"),
    tipo_medio: str = "efectivo",
    con_mesa: bool = False,
):
    company = await make_company(session)
    location = await make_location(session, company)
    category = await make_category(session, company)
    product = await make_product(session, company, category, precio_venta=precio_venta)
    register = await make_cash_register(session, company, location)
    payment_method = await make_payment_method(session, company, tipo=tipo_medio)
    roles = await seed_company(session, company)
    admin, _ = await make_user(session, company, roles["ADMIN"], [location])
    actor = await load_auth_context(session, admin.id)

    table = await make_table(session, location) if con_mesa else None

    order = await order_use_cases.create_order(
        session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mesa" if table is not None else "mostrador",
            table_id=table.id if table is not None else None,
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")
                ),
            ),
        ),
    )
    detail = await order_use_cases.get_order_detail(session, actor, order.id)
    item = detail.items[0]
    await order_use_cases.send_to_kitchen(session, actor, order.id, item.id)
    await order_use_cases.update_kitchen_status(session, actor, order.id, item.id, "en_preparacion")
    await order_use_cases.update_kitchen_status(session, actor, order.id, item.id, "listo")
    await order_use_cases.deliver_item(session, actor, order.id, item.id)
    await session.refresh(order)
    assert order.estado_servicio == "servida"

    cash_session = await cash_use_cases.open_cash_session(
        session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    return {
        "company": company,
        "location": location,
        "roles": roles,
        "actor": actor,
        "order": order,
        "cash_session": cash_session,
        "payment_method": payment_method,
        "register": register,
        "table": table,
    }


@pytest.mark.asyncio
async def test_registrar_pago_efectivo_exacto_caso_feliz(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )

    assert payment.monto == Decimal("10000")
    assert payment.monto_recibido == Decimal("10000")
    assert payment.vuelto == Decimal("0")
    assert payment.usuario_id == ctx["actor"].user_id
    assert payment.anulado is False


@pytest.mark.asyncio
async def test_registrar_pago_efectivo_con_vuelto_capa_monto_al_saldo(db_session: AsyncSession) -> None:
    """Criterio de aceptación explícito de §K: monto_recibido $15.000 sobre
    una orden de $10.000 en efectivo -> monto=$10.000, vuelto=$5.000."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("15000"),
        ),
    )

    assert payment.monto == Decimal("10000")
    assert payment.monto_recibido == Decimal("15000")
    assert payment.vuelto == Decimal("5000")


@pytest.mark.asyncio
async def test_registrar_pago_no_efectivo_que_excede_saldo_es_rechazado(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    tarjeta = await make_payment_method(db_session, ctx["company"], nombre="Visa", tipo="tarjeta")

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            RegisterPaymentInput(
                cash_session_id=ctx["cash_session"].id,
                payment_method_id=tarjeta.id,
                monto_recibido=Decimal("15000"),
            ),
        )


@pytest.mark.asyncio
async def test_registrar_pago_no_efectivo_exacto_sin_vuelto(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    tarjeta = await make_payment_method(db_session, ctx["company"], nombre="Visa", tipo="tarjeta")

    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=tarjeta.id,
            monto_recibido=Decimal("10000"),
        ),
    )
    assert payment.monto == Decimal("10000")
    assert payment.vuelto == Decimal("0")


@pytest.mark.asyncio
async def test_registrar_pago_sin_turno_abierto_es_rechazado(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await cash_use_cases.close_cash_session(
        db_session, ctx["actor"], ctx["cash_session"].id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            RegisterPaymentInput(
                cash_session_id=ctx["cash_session"].id,
                payment_method_id=ctx["payment_method"].id,
                monto_recibido=Decimal("10000"),
            ),
        )


@pytest.mark.asyncio
async def test_registrar_pago_sobre_orden_no_servida_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    actor = await load_auth_context(db_session, admin.id)

    order = await order_use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mostrador",
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")
                ),
            ),
        ),
    )
    # No se envió a cocina ni se entregó -> sigue "abierta", nunca "servida".
    cash_session = await cash_use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            actor,
            order.id,
            RegisterPaymentInput(
                cash_session_id=cash_session.id,
                payment_method_id=payment_method.id,
                monto_recibido=Decimal("10000"),
            ),
        )


@pytest.mark.asyncio
async def test_registrar_pago_sobre_orden_anulada_es_rechazado(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await order_use_cases.cancel_order(
        db_session, ctx["actor"], ctx["order"].id, CancelOrderInput(cancellation_reason_id=reason.id)
    )

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            RegisterPaymentInput(
                cash_session_id=ctx["cash_session"].id,
                payment_method_id=ctx["payment_method"].id,
                monto_recibido=Decimal("10000"),
            ),
        )


@pytest.mark.asyncio
async def test_anular_orden_con_pago_activo_es_rechazado(db_session: AsyncSession) -> None:
    """§F.5b (v1.4, Incremento 3, gap real encontrado al cerrar el
    Incremento 2, decisión tomada — opción (a): bloquear, no cascada).
    Modificación puntual a `cancel_order` (Módulo 02): el resto de su
    comportamiento (cascada de order_items, liberar mesa, etc.) sigue
    intacto — ver `tests/application/test_orders_use_cases.py` y
    `tests/api/test_orders*.py`, sin regresiones tras este cambio."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    with pytest.raises(ValidationError):
        await order_use_cases.cancel_order(
            db_session, ctx["actor"], ctx["order"].id, CancelOrderInput(cancellation_reason_id=reason.id)
        )

    await db_session.refresh(ctx["order"])
    assert ctx["order"].estado_servicio == "servida"


@pytest.mark.asyncio
async def test_anular_orden_es_valida_una_vez_anulados_los_pagos_activos(db_session: AsyncSession) -> None:
    """Confirma el camino correcto que documenta §F.5b: anular el pago
    primero, y recién entonces la orden se puede anular. `void_payment`
    todavía no existe en este punto del archivo (se agrega más abajo en el
    mismo módulo) — acá se simula la anulación del pago directo sobre el
    modelo para no depender del orden de definición del resto del
    incremento."""
    from gastroerp.domain.cash.models import Payment

    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )
    payment_row = await db_session.get(Payment, payment.id)
    payment_row.anulado = True
    await db_session.commit()

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    cancelled = await order_use_cases.cancel_order(
        db_session, ctx["actor"], ctx["order"].id, CancelOrderInput(cancellation_reason_id=reason.id)
    )
    assert cancelled.estado_servicio == "anulada"


@pytest.mark.asyncio
async def test_registrar_segundo_pago_sobre_orden_ya_totalmente_pagada_es_rechazado(
    db_session: AsyncSession,
) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            RegisterPaymentInput(
                cash_session_id=ctx["cash_session"].id,
                payment_method_id=ctx["payment_method"].id,
                monto_recibido=Decimal("1000"),
            ),
        )


@pytest.mark.asyncio
async def test_pagos_parciales_que_suman_el_total_permiten_cerrar(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("6000"),
        ),
    )

    closed = await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)
    assert closed.estado_servicio == "cerrada"


@pytest.mark.asyncio
async def test_registrar_pago_en_caja_de_otro_local_es_rechazado(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    otro_local = await make_location(db_session, ctx["company"], nombre="Otro Local")
    otra_caja = await make_cash_register(db_session, ctx["company"], otro_local, nombre="Caja Otro Local")
    otra_sesion = await cash_use_cases.open_cash_session(
        db_session, ctx["actor"], OpenCashSessionInput(cash_register_id=otra_caja.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            RegisterPaymentInput(
                cash_session_id=otra_sesion.id,
                payment_method_id=ctx["payment_method"].id,
                monto_recibido=Decimal("10000"),
            ),
        )


@pytest.mark.asyncio
async def test_primer_pago_pone_la_mesa_en_pago_y_cierre_la_libera(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(
        db_session, precio_venta=Decimal("10000"), con_mesa=True
    )
    assert ctx["table"] is not None

    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )
    await db_session.refresh(ctx["table"])
    assert ctx["table"].estado == "en_pago"

    await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)
    await db_session.refresh(ctx["table"])
    assert ctx["table"].estado == "libre"


@pytest.mark.asyncio
async def test_cerrar_orden_sin_cuadre_exacto_es_rechazado_informando_saldo(
    db_session: AsyncSession,
) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )

    with pytest.raises(ValidationError) as exc_info:
        await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)
    assert "6000" in str(exc_info.value)


@pytest.mark.asyncio
async def test_cerrar_orden_dos_veces_da_conflicto(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )
    await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)

    with pytest.raises(ConflictError):
        await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)


@pytest.mark.asyncio
async def test_cerrar_orden_que_nunca_llego_a_servida_da_conflicto(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    actor = await load_auth_context(db_session, admin.id)

    order = await order_use_cases.create_order(
        db_session,
        actor,
        CreateOrderInput(
            client_request_id=uuid.uuid4(),
            location_id=location.id,
            tipo="mostrador",
            items=(
                CreateOrderItemInput(
                    client_request_id=uuid.uuid4(), product_id=product.id, cantidad=Decimal("1")
                ),
            ),
        ),
    )

    with pytest.raises(ConflictError):
        await payment_use_cases.close_order(db_session, actor, order.id)


@pytest.mark.asyncio
async def test_cerrar_orden_de_otra_empresa_da_404(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    admin_b, _ = await make_user(db_session, company_b, roles_b["ADMIN"], [location_b])
    actor_b = await load_auth_context(db_session, admin_b.id)

    with pytest.raises(NotFoundError):
        await payment_use_cases.close_order(db_session, actor_b, ctx["order"].id)


@pytest.mark.asyncio
async def test_cerrar_turno_incluye_pagos_en_efectivo_del_turno_en_efectivo_esperado(
    db_session: AsyncSession,
) -> None:
    """§D/§F.7 (resto del Incremento 2): efectivo_esperado = fondo inicial +
    pagos en efectivo del turno + ingresos - egresos/retiros."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )

    closed_session = await cash_use_cases.close_cash_session(
        db_session,
        ctx["actor"],
        ctx["cash_session"].id,
        CloseCashSessionInput(efectivo_contado=Decimal("10000")),
    )

    assert closed_session.efectivo_esperado == Decimal("10000")
    assert closed_session.diferencia == Decimal("0")


@pytest.mark.asyncio
async def test_cerrar_turno_no_incluye_pagos_no_efectivo(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    tarjeta = await make_payment_method(db_session, ctx["company"], nombre="Visa", tipo="tarjeta")
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=tarjeta.id,
            monto_recibido=Decimal("10000"),
        ),
    )

    closed_session = await cash_use_cases.close_cash_session(
        db_session, ctx["actor"], ctx["cash_session"].id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
    )
    assert closed_session.efectivo_esperado == Decimal("0")


# --------------------------------------------------------------------------
# Anulación de pago (Incremento 3, §F.5) — payments.void / .void_after_close
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_void_payment_orden_servida_gerente_alcanza(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )
    gerente, _ = await make_user(db_session, ctx["company"], ctx["roles"]["GERENTE"], [ctx["location"]])
    gerente_actor = await load_auth_context(db_session, gerente.id)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    voided = await payment_use_cases.void_payment(
        db_session,
        gerente_actor,
        ctx["order"].id,
        payment.id,
        VoidPaymentInput(cancellation_reason_id=reason.id, cancelacion_detalle="Cobro duplicado"),
    )

    assert voided.anulado is True
    assert voided.cancellation_reason_id == reason.id
    await db_session.refresh(ctx["order"])
    assert ctx["order"].estado_servicio == "servida"


@pytest.mark.asyncio
async def test_void_payment_orden_cerrada_gerente_es_rechazado(db_session: AsyncSession) -> None:
    """Criterio de aceptación explícito de §K: anular un pago de una orden
    ya CERRADA requiere payments.void_after_close, exclusivo ADMIN —
    GERENTE no alcanza aunque tenga payments.void."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )
    await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)

    gerente, _ = await make_user(db_session, ctx["company"], ctx["roles"]["GERENTE"], [ctx["location"]])
    gerente_actor = await load_auth_context(db_session, gerente.id)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    with pytest.raises(ForbiddenError):
        await payment_use_cases.void_payment(
            db_session,
            gerente_actor,
            ctx["order"].id,
            payment.id,
            VoidPaymentInput(cancellation_reason_id=reason.id),
        )

    await db_session.refresh(ctx["order"])
    assert ctx["order"].estado_servicio == "cerrada"
    await db_session.refresh(payment)
    assert payment.anulado is False


@pytest.mark.asyncio
async def test_void_payment_orden_cerrada_admin_revierte_a_servida(db_session: AsyncSession) -> None:
    """Criterio de aceptación explícito de §K: ADMIN anula el pago de una
    orden CERRADA -> el pago queda anulado y la orden vuelve a SERVIDA
    automáticamente, en la misma transacción."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )
    closed = await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)
    assert closed.estado_servicio == "cerrada"

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    voided = await payment_use_cases.void_payment(
        db_session,
        ctx["actor"],  # ADMIN
        ctx["order"].id,
        payment.id,
        VoidPaymentInput(cancellation_reason_id=reason.id, cancelacion_detalle="Error de cuadre"),
    )

    assert voided.anulado is True
    await db_session.refresh(ctx["order"])
    assert ctx["order"].estado_servicio == "servida"


@pytest.mark.asyncio
async def test_void_payment_ya_anulado_es_rechazado(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await payment_use_cases.void_payment(
        db_session, ctx["actor"], ctx["order"].id, payment.id, VoidPaymentInput(cancellation_reason_id=reason.id)
    )

    with pytest.raises(ValidationError):
        await payment_use_cases.void_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            payment.id,
            VoidPaymentInput(cancellation_reason_id=reason.id),
        )


@pytest.mark.asyncio
async def test_void_payment_inexistente_da_404(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    with pytest.raises(NotFoundError):
        await payment_use_cases.void_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            uuid.uuid4(),
            VoidPaymentInput(cancellation_reason_id=reason.id),
        )


# --------------------------------------------------------------------------
# Propina (gap real cerrado antes del frontend de Caja, 08_MODULE_03_CAJA_SPEC.md
# §F.4b): campo independiente de monto/monto_recibido/vuelto, nunca participa
# del cuadre de la orden ni del arqueo de caja (`efectivo_esperado`).
# `orders.propina_total` se recalcula sobre los pagos activos del turno.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_registrar_pago_sin_propina_queda_en_cero(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("10000"),
        ),
    )
    assert payment.propina == Decimal("0")
    await db_session.refresh(ctx["order"])
    assert ctx["order"].propina_total == Decimal("0")


@pytest.mark.asyncio
async def test_registrar_pago_con_propina_no_altera_monto_de_venta(db_session: AsyncSession) -> None:
    """§1: la propina nunca debe confundirse con el monto de venta usado
    para cuadrar la orden — `monto`/`monto_recibido`/`vuelto` quedan
    exactamente iguales a como quedarían sin propina."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("15000"),
            propina=Decimal("1000"),
        ),
    )
    assert payment.monto == Decimal("10000")
    assert payment.monto_recibido == Decimal("15000")
    assert payment.vuelto == Decimal("5000")
    assert payment.propina == Decimal("1000")

    await db_session.refresh(ctx["order"])
    assert ctx["order"].total == Decimal("10000")
    assert ctx["order"].propina_total == Decimal("1000")

    closed = await payment_use_cases.close_order(db_session, ctx["actor"], ctx["order"].id)
    assert closed.estado_servicio == "cerrada"


@pytest.mark.asyncio
async def test_propina_negativa_es_rechazada(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    with pytest.raises(ValidationError):
        await payment_use_cases.register_payment(
            db_session,
            ctx["actor"],
            ctx["order"].id,
            RegisterPaymentInput(
                cash_session_id=ctx["cash_session"].id,
                payment_method_id=ctx["payment_method"].id,
                monto_recibido=Decimal("10000"),
                propina=Decimal("-1"),
            ),
        )


@pytest.mark.asyncio
async def test_multiples_pagos_con_propina_suman_en_orders_propina_total(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
            propina=Decimal("500"),
        ),
    )
    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("6000"),
            propina=Decimal("300"),
        ),
    )

    await db_session.refresh(ctx["order"])
    assert ctx["order"].propina_total == Decimal("800")
    assert ctx["order"].total == Decimal("10000")


@pytest.mark.asyncio
async def test_void_payment_resta_propina_del_total_de_la_orden(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
            propina=Decimal("500"),
        ),
    )
    await db_session.refresh(ctx["order"])
    assert ctx["order"].propina_total == Decimal("500")

    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    await payment_use_cases.void_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        payment.id,
        VoidPaymentInput(cancellation_reason_id=reason.id),
    )

    await db_session.refresh(ctx["order"])
    assert ctx["order"].propina_total == Decimal("0")


@pytest.mark.asyncio
async def test_propina_en_efectivo_no_participa_del_efectivo_esperado(db_session: AsyncSession) -> None:
    """Decisión explícita del Product Owner (AskUserQuestion, este
    incremento): la propina NO cuenta para el arqueo — `efectivo_esperado`
    sigue sumando solo `payments.monto` en efectivo, nunca `payments.propina`."""
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))

    await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("11000"),
            propina=Decimal("1000"),
        ),
    )

    closed_session = await cash_use_cases.close_cash_session(
        db_session,
        ctx["actor"],
        ctx["cash_session"].id,
        CloseCashSessionInput(efectivo_contado=Decimal("10000")),
    )
    # Si la propina hubiese entrado al arqueo, efectivo_esperado sería 11000.
    assert closed_session.efectivo_esperado == Decimal("10000")
    assert closed_session.diferencia == Decimal("0")


@pytest.mark.asyncio
async def test_void_payment_cajero_sin_permiso_es_rechazado(db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session(db_session, precio_venta=Decimal("10000"))
    payment = await payment_use_cases.register_payment(
        db_session,
        ctx["actor"],
        ctx["order"].id,
        RegisterPaymentInput(
            cash_session_id=ctx["cash_session"].id,
            payment_method_id=ctx["payment_method"].id,
            monto_recibido=Decimal("4000"),
        ),
    )
    cajero, _ = await make_user(db_session, ctx["company"], ctx["roles"]["CAJERO"], [ctx["location"]])
    cajero_actor = await load_auth_context(db_session, cajero.id)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    with pytest.raises(ForbiddenError):
        await payment_use_cases.void_payment(
            db_session,
            cajero_actor,
            ctx["order"].id,
            payment.id,
            VoidPaymentInput(cancellation_reason_id=reason.id),
        )
