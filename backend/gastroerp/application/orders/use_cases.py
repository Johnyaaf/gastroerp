"""
Casos de uso de órdenes e ítems de orden — 06_MODULE_02_SPEC.md §D, §E, §F,
§K. Incremento 3 del Módulo 02: anulación completa de orden (`orders.cancel`,
GERENTE/ADMIN), liberación de mesa, cancelación en cascada de los
order_items no terminales que queden.

Concurrencia (02_ARCHITECTURE.md §5.2, 06_MODULE_02_SPEC.md §F.1):
- Apertura de mesa: `UPDATE tables ... WHERE estado = 'libre'` condicional.
- Correlativo diario: `INSERT ... ON CONFLICT DO UPDATE` atómico (§D), sin
  bloqueo explícito adicional — ver `_assign_numero_diario`.
- Total de la orden: `SELECT ... FOR UPDATE` sobre la fila de la orden antes
  de recalcular, en la misma transacción que agrega, cancela, o transiciona
  un ítem — ver `_recalculate_total`.
- `orders.estado_servicio` (SERVIDA/EN_PREPARACION): mismo bloqueo
  (`SELECT ... FOR UPDATE`) — ver `_recalculate_estado_servicio`, el único
  punto que decide esta transición, llamado incondicionalmente desde las
  CINCO operaciones que mutan `order_items` (envío a comanda, estado de
  cocina, entrega, cancelación, y agregar un ítem — corrección post-
  Incremento 2, donde `cancel_item` se quedó afuera, y decisión del
  Product Owner post-Incremento 3: agregar un ítem a una orden `servida`
  está permitido y la revierte a `en_preparacion`).
- Transición de estado de ítem (envío a comanda, estado de cocina, entrega,
  cancelación): `UPDATE ... WHERE estado = :origen_esperado` condicional —
  nunca se pre-valida el estado con una lectura simple antes del UPDATE (el
  bug real corregido en el Incremento 1: esa lectura puede quedar obsoleta
  bajo concurrencia real y producir el código de error equivocado). La única
  excepción deliberada es la cancelación escalonada (`cancel_item`), que sí
  necesita leer el estado ANTES de decidir qué permiso exigir — ver el
  comentario en esa función sobre por qué esa lectura es segura ahí.
- Anulación de orden (`cancel_order`): mismo `UPDATE ... WHERE
  estado_servicio IN (...)` condicional — un segundo intento sobre una
  orden ya anulada, o sobre una orden que otro dispositivo anuló primero,
  falla con 409.
- `add_item` ahora toma `SELECT ... FOR UPDATE` sobre la orden ANTES de
  insertar el ítem (corrección de este incremento): antes leía
  `estado_servicio` sin bloqueo, lo que permitía — bajo una carrera real
  contra `cancel_order` — insertar un ítem "vivo" en una orden que, para el
  momento del commit, ya estaba anulada. El `UPDATE` de `cancel_order`
  toma el mismo lock de fila (todo `UPDATE` en Postgres lo hace,
  explícito o no), así que ambas operaciones quedan serializadas por la
  fila de la orden — ver el test de concurrencia dedicado.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.orders.dto import (
    CancelOrderInput,
    CancelOrderItemInput,
    CreateOrderInput,
    CreateOrderItemInput,
)
from gastroerp.application.orders.shared import (
    assert_modifier_associated_with_product,
    get_location_in_scope,
    get_modifier_in_company,
    get_order_item_or_404,
    get_order_or_404,
    write_order_audit,
)
from gastroerp.application.products.shared import get_product_or_404
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.cash.models import Payment
from gastroerp.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.orders.models import Order, OrderDailyCounter, OrderItem, OrderItemModifier
from gastroerp.domain.orders.transitions import prerequisite_state, required_cancellation_permission
from gastroerp.domain.products.models import ProductVariant
from gastroerp.domain.tables.models import Table


@dataclass(frozen=True)
class OrderItemModifierDetail:
    modifier_id: uuid.UUID
    precio_adicional: Decimal


@dataclass(frozen=True)
class OrderDetail:
    order: Order
    items: list[OrderItem]
    modifiers_by_item: dict[uuid.UUID, list[OrderItemModifierDetail]]
    payments: list[Payment]


# --------------------------------------------------------------------------
# Idempotencia (client_request_id)
# --------------------------------------------------------------------------


async def _find_order_by_client_request_id(
    session: AsyncSession, actor: AuthContext, client_request_id: uuid.UUID
) -> Order | None:
    stmt = select(Order).where(
        Order.company_id == actor.company_id, Order.client_request_id == client_request_id
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _find_item_by_client_request_id(
    session: AsyncSession, actor: AuthContext, client_request_id: uuid.UUID
) -> OrderItem | None:
    stmt = (
        select(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.company_id == actor.company_id, OrderItem.client_request_id == client_request_id)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


# --------------------------------------------------------------------------
# Correlativo diario y apertura de mesa
# --------------------------------------------------------------------------


async def _assign_numero_diario(session: AsyncSession, location_id: uuid.UUID) -> int:
    """UPSERT atómico (06_MODULE_02_SPEC.md §D) — Postgres serializa los
    incrementos concurrentes vía el propio `ON CONFLICT DO UPDATE`, sin
    `SELECT ... FOR UPDATE` explícito."""
    stmt = (
        pg_insert(OrderDailyCounter)
        .values(location_id=location_id, fecha=func.current_date(), ultimo_numero=1)
        .on_conflict_do_update(
            index_elements=["location_id", "fecha"],
            set_={"ultimo_numero": OrderDailyCounter.ultimo_numero + 1},
        )
        .returning(OrderDailyCounter.ultimo_numero)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def _open_table(session: AsyncSession, table: Table) -> None:
    result = await session.execute(
        update(Table).where(Table.id == table.id, Table.estado == "libre").values(estado="ocupada")
    )
    if result.rowcount != 1:
        raise ConflictError("La mesa ya está ocupada")


# --------------------------------------------------------------------------
# Total (recalculado transaccionalmente, nunca confiado al cliente)
# --------------------------------------------------------------------------


async def _recalculate_total(session: AsyncSession, order_id: uuid.UUID) -> None:
    locked_order = (
        await session.execute(select(Order).where(Order.id == order_id).with_for_update())
    ).scalar_one()

    base_stmt = select(
        func.coalesce(func.sum(OrderItem.cantidad * OrderItem.precio_unitario), 0)
    ).where(OrderItem.order_id == order_id, OrderItem.estado != "cancelado")
    base_total = (await session.execute(base_stmt)).scalar_one()

    # Usa el snapshot order_item_modifiers.precio_adicional (copiado al
    # agregar el modificador), no el precio ACTUAL de modifiers — corrección
    # post-Incremento 1 (§D): un cambio de precio en el catálogo no debe
    # alterar el total de ítems ya agregados.
    modifiers_stmt = (
        select(func.coalesce(func.sum(OrderItem.cantidad * OrderItemModifier.precio_adicional), 0))
        .select_from(OrderItem)
        .join(OrderItemModifier, OrderItemModifier.order_item_id == OrderItem.id)
        .where(OrderItem.order_id == order_id, OrderItem.estado != "cancelado")
    )
    modifiers_total = (await session.execute(modifiers_stmt)).scalar_one()

    locked_order.total = base_total + modifiers_total


# --------------------------------------------------------------------------
# Alta de ítem (compartida entre "crear orden con ítems" y "agregar ítem")
# --------------------------------------------------------------------------


async def _insert_item(
    session: AsyncSession, actor: AuthContext, order: Order, data: CreateOrderItemInput
) -> OrderItem:
    if data.cantidad <= Decimal("0"):
        raise ValidationError("La cantidad debe ser mayor a 0")

    product = await get_product_or_404(session, actor, data.product_id)

    variant: ProductVariant | None = None
    if data.product_variant_id is not None:
        variant = await session.get(ProductVariant, data.product_variant_id)
        if variant is None or variant.product_id != product.id:
            raise NotFoundError("Variante no encontrada")

    precio_unitario = (
        variant.precio_venta_override
        if variant is not None and variant.precio_venta_override is not None
        else product.precio_venta
    )

    item = OrderItem(
        id=uuid.uuid4(),
        order_id=order.id,
        product_id=product.id,
        product_variant_id=variant.id if variant is not None else None,
        client_request_id=data.client_request_id,
        cantidad=data.cantidad,
        precio_unitario=precio_unitario,
        estado="nuevo",
        recipe_id=None,
        comentario=data.comentario,
    )
    session.add(item)
    await session.flush()

    for modifier_id in data.modifier_ids:
        modifier = await get_modifier_in_company(session, actor, modifier_id)
        await assert_modifier_associated_with_product(
            session, modifier, product.id, variant.id if variant is not None else None
        )
        session.add(
            OrderItemModifier(
                id=uuid.uuid4(),
                order_item_id=item.id,
                modifier_id=modifier.id,
                precio_adicional=modifier.precio_adicional,
            )
        )
    await session.flush()

    return item


# --------------------------------------------------------------------------
# Casos de uso públicos
# --------------------------------------------------------------------------


async def create_order(
    session: AsyncSession, actor: AuthContext, data: CreateOrderInput, ip: str | None = None
) -> Order:
    existing = await _find_order_by_client_request_id(session, actor, data.client_request_id)
    if existing is not None:
        return existing

    if data.tipo not in ("mesa", "mostrador"):
        raise ValidationError("Tipo de orden inválido")

    location = await get_location_in_scope(session, actor, data.location_id)

    table: Table | None = None
    if data.tipo == "mesa":
        if data.table_id is None:
            raise ValidationError("table_id es obligatorio para órdenes tipo mesa")
        table = await session.get(Table, data.table_id)
        if table is None or table.location_id != location.id:
            raise NotFoundError("Mesa no encontrada")
    elif data.table_id is not None:
        raise ValidationError("table_id no aplica para órdenes tipo mostrador")

    numero_diario = await _assign_numero_diario(session, location.id)

    if table is not None:
        await _open_table(session, table)

    order = Order(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        location_id=location.id,
        table_id=table.id if table is not None else None,
        tipo=data.tipo,
        numero_diario=numero_diario,
        client_request_id=data.client_request_id,
        estado_servicio="abierta",
        usuario_id=actor.user_id,
        total=Decimal("0"),
        descuento_total=Decimal("0"),
        propina_total=Decimal("0"),
    )
    session.add(order)
    await session.flush()

    for item_input in data.items:
        await _insert_item(session, actor, order, item_input)

    if data.items:
        await _recalculate_total(session, order.id)

    await session.commit()
    await session.refresh(order)
    return order


async def add_item(
    session: AsyncSession,
    actor: AuthContext,
    order_id: uuid.UUID,
    data: CreateOrderItemInput,
    ip: str | None = None,
) -> OrderItem:
    order = await get_order_or_404(session, actor, order_id)

    existing = await _find_item_by_client_request_id(session, actor, data.client_request_id)
    if existing is not None:
        return existing

    # Bloquea la fila de la orden ANTES de insertar el ítem (corrección
    # Incremento 3): una lectura simple de `estado_servicio` acá dejaría
    # una ventana de carrera contra `cancel_order` — el `UPDATE` de esa
    # función toma el mismo lock de fila, así que ambas quedan
    # serializadas y esta lectura ya ve el estado final, no uno obsoleto.
    locked_order = (
        await session.execute(select(Order).where(Order.id == order.id).with_for_update())
    ).scalar_one()
    if locked_order.estado_servicio == "anulada":
        raise ValidationError("No se pueden agregar ítems a una orden anulada")

    item = await _insert_item(session, actor, order, data)
    await _recalculate_total(session, order.id)
    await _recalculate_estado_servicio(session, order.id)

    await session.commit()
    await session.refresh(item)
    return item


_SIMPLE_CANCEL_STATES: tuple[str, ...] = ("nuevo", "recibido")
_ESCALATED_CANCEL_STATES: tuple[str, ...] = ("en_preparacion", "listo")


async def cancel_item(
    session: AsyncSession,
    actor: AuthContext,
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    data: CancelOrderItemInput,
    ip: str | None = None,
) -> OrderItem:
    order, item = await get_order_item_or_404(session, actor, order_id, item_id)

    reason = await session.get(CancellationReason, data.cancellation_reason_id)
    if reason is None:
        raise NotFoundError("Motivo de cancelación no encontrado")

    # Cancelación escalonada por estado y permiso (§O). A diferencia del
    # resto de las transiciones de este archivo, ACÁ sí se lee `item.estado`
    # antes del UPDATE — es la única forma de saber qué permiso exigir. Esto
    # es seguro porque los estados de order_items solo avanzan hacia
    # adelante, nunca retroceden: el tramo de permiso requerido para un
    # estado observado nunca se vuelve MÁS permisivo con el tiempo, solo
    # igual o más restrictivo (nuevo/recibido -> en_preparacion/listo ->
    # entregado/cancelado). Por eso un 403 decidido sobre el estado
    # observado nunca "esconde" una operación que en realidad sería válida.
    #
    # Lo que SÍ debe evitarse (y es la razón de que el UPDATE de abajo esté
    # acotado al mismo tramo que ya se autorizó, no a "cualquier estado
    # cancelable"): que un GARZÓN sin `order_items.cancel_in_progress` gane
    # una carrera contra una transición de cocina y termine cancelando un
    # ítem que ya pasó a en_preparacion/listo. El WHERE del UPDATE solo
    # matchea el tramo verificado — si el ítem avanzó de tramo entre la
    # lectura y el UPDATE, el UPDATE falla con 409 (nunca ejecuta la
    # cancelación fuera del permiso ya comprobado).
    observed_estado = item.estado
    required_permission = required_cancellation_permission(observed_estado)
    if required_permission is None:
        # entregado/cancelado: ninguna vía en este módulo, sin importar el
        # permiso que tenga el actor (decisión §O, sin excepción). No hay
        # carrera posible que evitar acá: son estados terminales, no existe
        # ninguna transición que salga de ellos en este módulo.
        raise ConflictError("El ítem no está en un estado cancelable")

    if not actor.has_permission(required_permission):
        raise ForbiddenError("No tiene permiso para cancelar un ítem en este estado")

    allowed_states_for_update = (
        _ESCALATED_CANCEL_STATES
        if required_permission == "order_items.cancel_in_progress"
        else _SIMPLE_CANCEL_STATES
    )
    stmt = (
        update(OrderItem)
        .where(OrderItem.id == item.id, OrderItem.estado.in_(allowed_states_for_update))
        .values(
            estado="cancelado",
            cancellation_reason_id=reason.id,
            cancelacion_detalle=data.cancelacion_detalle,
            cancelado_en=func.now(),
        )
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError("El ítem no está en un estado cancelable con el permiso disponible")

    await session.refresh(item)
    await _recalculate_total(session, order.id)
    await _recalculate_estado_servicio(session, order.id)

    accion = (
        "order_item.cancel_in_progress"
        if required_permission == "order_items.cancel_in_progress"
        else "order_item.cancel"
    )
    await write_order_audit(
        session,
        actor,
        accion=accion,
        entidad="order_item",
        entidad_id=item.id,
        valor_anterior={"estado": observed_estado},
        valor_nuevo={
            "estado": "cancelado",
            "cancellation_reason_id": str(reason.id),
            "cancelacion_detalle": data.cancelacion_detalle,
        },
        ip=ip,
    )
    await session.commit()
    return item


# --------------------------------------------------------------------------
# Anulación de orden completa
# --------------------------------------------------------------------------


_CANCELLABLE_ORDER_SERVICE_STATES: tuple[str, ...] = ("abierta", "en_preparacion", "servida")


async def cancel_order(
    session: AsyncSession,
    actor: AuthContext,
    order_id: uuid.UUID,
    data: CancelOrderInput,
    ip: str | None = None,
) -> Order:
    """
    Anulación completa de orden (06_MODULE_02_SPEC.md §F.5, §G:
    `orders.cancel`, exclusivo GERENTE/ADMIN — verificado por la capa API,
    no acá). Transaccional: anula la orden, libera la mesa si `tipo =
    mesa`, y cancela en cascada cualquier `order_item` que siga en un
    estado no terminal (decisión del Product Owner para este incremento:
    dejarlos huérfanos en un estado "vivo" bajo una orden ya muerta sería
    un dato inconsistente que ninguna pantalla/reporte futuro podría leer
    con confianza).

    Los ítems ya `entregado` NO se tocan — cancelar desde `entregado` sigue
    sin tener ninguna vía en este módulo (§O), ni siquiera como efecto de
    anular la orden completa.

    08_MODULE_03_CAJA_SPEC.md §F.5b (Incremento 3 del Módulo 03, gap real
    encontrado al cerrar el Incremento 2): se rechaza (422) si la orden
    tiene algún `payment` en `anulado = false` — a diferencia de los
    `order_items` pendientes, un pago es dinero real, no se anula en
    cascada como efecto secundario. Por eso esta función ahora toma
    `SELECT ... FOR UPDATE` sobre la orden ANTES de decidir, en vez del
    `UPDATE` condicional que usaba antes solo, mismo motivo que
    `application/cash/payments.py::register_payment` toma el mismo lock
    antes de insertar un pago — sin este lock compartido, un pago podría
    colarse entre el chequeo de abajo y la anulación.
    """
    order = await get_order_or_404(session, actor, order_id)

    reason = await session.get(CancellationReason, data.cancellation_reason_id)
    if reason is None:
        raise NotFoundError("Motivo de cancelación no encontrado")

    locked_order = (
        await session.execute(select(Order).where(Order.id == order.id).with_for_update())
    ).scalar_one()

    observed_estado = locked_order.estado_servicio
    if observed_estado not in _CANCELLABLE_ORDER_SERVICE_STATES:
        raise ConflictError("La orden no está en un estado que permita anularla")

    has_active_payment_stmt = (
        select(Payment.id)
        .where(Payment.order_id == locked_order.id, Payment.anulado.is_(False))
        .limit(1)
    )
    has_active_payment = (
        await session.execute(has_active_payment_stmt)
    ).scalar_one_or_none() is not None
    if has_active_payment:
        raise ValidationError(
            "No se puede anular una orden con pagos activos registrados. Anule los pagos primero."
        )

    await session.execute(
        update(Order)
        .where(Order.id == order.id)
        .values(
            estado_servicio="anulada",
            cancellation_reason_id=reason.id,
            cancelacion_detalle=data.cancelacion_detalle,
            anulada_en=func.now(),
            anulada_por=actor.user_id,
        )
    )

    await session.refresh(order)

    if order.table_id is not None:
        await session.execute(update(Table).where(Table.id == order.table_id).values(estado="libre"))

    non_terminal_items_stmt = select(OrderItem).where(
        OrderItem.order_id == order.id, OrderItem.estado.in_(_NON_TERMINAL_ITEM_STATES)
    )
    non_terminal_items = list((await session.execute(non_terminal_items_stmt)).scalars().all())
    for item in non_terminal_items:
        item_previous_estado = item.estado
        item_stmt = (
            update(OrderItem)
            .where(OrderItem.id == item.id, OrderItem.estado == item_previous_estado)
            .values(
                estado="cancelado",
                cancellation_reason_id=reason.id,
                cancelacion_detalle=data.cancelacion_detalle,
                cancelado_en=func.now(),
            )
        )
        item_result = await session.execute(item_stmt)
        if item_result.rowcount != 1:
            # Otro dispositivo transicionó este ítem en el mismo instante
            # (ej. cocina lo marcó "listo" justo antes de la cascada) — no
            # aborta la anulación de la orden completa, la cascada es
            # best-effort sobre el estado que cada ítem tenga en ESE
            # momento; el ítem seguirá su propio camino normal después,
            # que ya rechaza cualquier transición sobre una orden anulada
            # por el resto de las funciones de este módulo.
            continue
        await write_order_audit(
            session,
            actor,
            accion="order_item.cancel",
            entidad="order_item",
            entidad_id=item.id,
            valor_anterior={"estado": item_previous_estado},
            valor_nuevo={
                "estado": "cancelado",
                "cancellation_reason_id": str(reason.id),
                "cancelacion_detalle": data.cancelacion_detalle,
                "motivo": "orden anulada",
            },
            ip=ip,
        )

    await _recalculate_total(session, order.id)

    await write_order_audit(
        session,
        actor,
        accion="order.cancel",
        entidad="order",
        entidad_id=order.id,
        valor_anterior={"estado_servicio": observed_estado},
        valor_nuevo={
            "estado_servicio": "anulada",
            "cancellation_reason_id": str(reason.id),
            "cancelacion_detalle": data.cancelacion_detalle,
        },
        ip=ip,
    )
    await session.commit()
    return order


# --------------------------------------------------------------------------
# Transiciones de cocina y entrega
# --------------------------------------------------------------------------


async def _advance_order_to_en_preparacion_if_needed(session: AsyncSession, order_id: uuid.UUID) -> None:
    """Dispara `orders.estado_servicio: abierta -> en_preparacion` cuando el
    primer order_item de la orden llega a `recibido` (§E). `UPDATE ... WHERE
    estado_servicio = 'abierta'` condicional: si ya avanzó (otro ítem llegó
    primero), no hace nada — no hace falta bloqueo explícito, el propio
    WHERE lo vuelve un no-op idempotente."""
    await session.execute(
        update(Order)
        .where(Order.id == order_id, Order.estado_servicio == "abierta")
        .values(estado_servicio="en_preparacion")
    )


_NON_TERMINAL_ITEM_STATES: tuple[str, ...] = ("nuevo", "recibido", "en_preparacion", "listo")


async def _recalculate_estado_servicio(session: AsyncSession, order_id: uuid.UUID) -> None:
    """
    Único punto de recálculo de `servida`/`en_preparacion` (06_MODULE_02_SPEC.md
    §E, corrección post-Incremento 2 + decisión del Product Owner post-
    Incremento 3: agregar un ítem a una orden `servida` está permitido y la
    hace volver a `en_preparacion`). Se llama INCONDICIONALMENTE después de
    las CINCO operaciones que mutan `order_items` — envío a comanda, estado
    de cocina, entrega, cancelación, y agregar un ítem — nunca como una
    lista de casos especiales que se pueda volver a olvidar un camino (eso
    fue exactamente el gap real del Incremento 2 con `cancel_item`).

    Condición SERVIDA: al menos un ítem `entregado` Y ningún ítem en estado
    no terminal. Una orden vaciada por cancelaciones (cero entregados) NO
    pasa a `servida` — nada se sirvió.

    `servida` NO es un estado final feliz que solo se abandona por
    anulación: si aparece un ítem no terminal en una orden `servida` (ej.
    se agrega un postre después de la entrega completa), la orden vuelve a
    `en_preparacion` — es el comportamiento esperado de un restaurante
    real, no un caso especial.

    Mismo bloqueo transaccional ya usado para `total`: `SELECT ... FOR
    UPDATE` sobre la orden antes de decidir, en la misma transacción que la
    transición/alta del ítem.
    """
    locked_order = (
        await session.execute(select(Order).where(Order.id == order_id).with_for_update())
    ).scalar_one()

    if locked_order.estado_servicio in ("anulada", "cerrada"):
        return

    non_terminal_stmt = select(func.count()).select_from(OrderItem).where(
        OrderItem.order_id == order_id, OrderItem.estado.in_(_NON_TERMINAL_ITEM_STATES)
    )
    non_terminal = (await session.execute(non_terminal_stmt)).scalar_one()
    if non_terminal > 0:
        if locked_order.estado_servicio == "servida":
            locked_order.estado_servicio = "en_preparacion"
        return

    if locked_order.estado_servicio == "servida":
        return

    delivered_stmt = select(func.count()).select_from(OrderItem).where(
        OrderItem.order_id == order_id, OrderItem.estado == "entregado"
    )
    delivered = (await session.execute(delivered_stmt)).scalar_one()
    if delivered > 0:
        locked_order.estado_servicio = "servida"


async def send_to_kitchen(
    session: AsyncSession, actor: AuthContext, order_id: uuid.UUID, item_id: uuid.UUID, ip: str | None = None
) -> OrderItem:
    """`nuevo -> recibido` ("enviar a comanda"). Sin pre-chequeo de estado:
    el UPDATE condicional decide, cualquier fallo es 409 (§F.1)."""
    order, item = await get_order_item_or_404(session, actor, order_id, item_id)

    expected_from = prerequisite_state("recibido")
    stmt = (
        update(OrderItem)
        .where(OrderItem.id == item.id, OrderItem.estado == expected_from)
        .values(estado="recibido", enviado_a_cocina_en=func.now())
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError("El ítem no está en un estado que permita enviarlo a comanda")

    await session.refresh(item)
    await _advance_order_to_en_preparacion_if_needed(session, order.id)
    await _recalculate_estado_servicio(session, order.id)

    await session.commit()
    return item


_KITCHEN_STATUS_TARGETS: tuple[str, ...] = ("en_preparacion", "listo")
_KITCHEN_STATUS_TIMESTAMP_FIELD: dict[str, str] = {
    "en_preparacion": "en_preparacion_en",
    "listo": "listo_en",
}


async def update_kitchen_status(
    session: AsyncSession,
    actor: AuthContext,
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    target_estado: str,
    ip: str | None = None,
) -> OrderItem:
    """`recibido -> en_preparacion -> listo` (acción de cocina). `target_estado`
    debe ser el paso adyacente siguiente al estado actual — un salto (ej.
    `recibido -> listo` directo) es siempre rechazado (§J), igual que un
    `target_estado` que no sea uno de los dos válidos para este endpoint."""
    if target_estado not in _KITCHEN_STATUS_TARGETS:
        raise ValidationError(
            f"Estado inválido. Valores permitidos: {sorted(_KITCHEN_STATUS_TARGETS)}"
        )

    order, item = await get_order_item_or_404(session, actor, order_id, item_id)

    expected_from = prerequisite_state(target_estado)
    timestamp_field = _KITCHEN_STATUS_TIMESTAMP_FIELD[target_estado]
    stmt = (
        update(OrderItem)
        .where(OrderItem.id == item.id, OrderItem.estado == expected_from)
        .values(**{"estado": target_estado, timestamp_field: func.now()})
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError(
            f"El ítem no está en el estado previo requerido ({expected_from}) para pasar a {target_estado}"
        )

    await session.refresh(item)
    await _recalculate_estado_servicio(session, order.id)

    await session.commit()
    return item


async def deliver_item(
    session: AsyncSession, actor: AuthContext, order_id: uuid.UUID, item_id: uuid.UUID, ip: str | None = None
) -> OrderItem:
    """`listo -> entregado` (decisión F: garzón/cajero/gerente/admin, nunca
    cocina — enforced vía RBAC en la capa API, no acá). Dispara el
    recálculo de `orders.estado_servicio` en la misma transacción."""
    order, item = await get_order_item_or_404(session, actor, order_id, item_id)

    expected_from = prerequisite_state("entregado")
    stmt = (
        update(OrderItem)
        .where(OrderItem.id == item.id, OrderItem.estado == expected_from)
        .values(estado="entregado", entregado_en=func.now())
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError("El ítem no está en estado 'listo', no se puede marcar como entregado")

    await session.refresh(item)
    await _recalculate_estado_servicio(session, order.id)

    await session.commit()
    return item


async def list_orders(
    session: AsyncSession,
    actor: AuthContext,
    *,
    estado: str | None = None,
    location_id: uuid.UUID | None = None,
    table_id: uuid.UUID | None = None,
    fecha: date | None = None,
    limit: int,
    offset: int,
) -> tuple[list[Order], int]:
    filters = [Order.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(Order.location_id.in_(actor.location_ids))
    if estado is not None:
        filters.append(Order.estado_servicio == estado)
    if location_id is not None:
        filters.append(Order.location_id == location_id)
    if table_id is not None:
        filters.append(Order.table_id == table_id)
    if fecha is not None:
        filters.append(func.date(Order.created_at) == fecha)

    total = (
        await session.execute(select(func.count()).select_from(Order).where(*filters))
    ).scalar_one()
    stmt = (
        select(Order).where(*filters).order_by(Order.created_at.desc()).limit(limit).offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_order_detail(session: AsyncSession, actor: AuthContext, order_id: uuid.UUID) -> OrderDetail:
    order = await get_order_or_404(session, actor, order_id)

    items_stmt = (
        select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.created_at)
    )
    items = list((await session.execute(items_stmt)).scalars().all())

    modifiers_by_item: dict[uuid.UUID, list[OrderItemModifierDetail]] = {item.id: [] for item in items}
    if items:
        modifiers_stmt = select(OrderItemModifier).where(
            OrderItemModifier.order_item_id.in_([item.id for item in items])
        )
        for row in (await session.execute(modifiers_stmt)).scalars().all():
            modifiers_by_item[row.order_item_id].append(
                OrderItemModifierDetail(modifier_id=row.modifier_id, precio_adicional=row.precio_adicional)
            )

    # 08_MODULE_03_CAJA_SPEC.md v1.5 §H (gap real encontrado al cerrar el
    # Incremento 3 de Módulo 03): activos Y anulados, mismo criterio que
    # items[] (siempre presente, nunca omitido) — el frontend necesita ver
    # ambos para distinguirlos sin una llamada aparte.
    payments_stmt = (
        select(Payment).where(Payment.order_id == order.id).order_by(Payment.created_at)
    )
    payments = list((await session.execute(payments_stmt)).scalars().all())

    return OrderDetail(order=order, items=items, modifiers_by_item=modifiers_by_item, payments=payments)
