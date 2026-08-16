"""
Casos de uso de órdenes e ítems de orden — 06_MODULE_02_SPEC.md §D, §E
(tramo `nuevo`/`recibido`), §F, §K. Incremento 1 del Módulo 02: crear orden
(vacía o con ítems), agregar ítem, cancelar ítem solo en el tramo
nuevo/recibido. Las transiciones de cocina/entrega y la cancelación
escalonada son el Incremento 2 (no se implementan aquí).

Concurrencia (02_ARCHITECTURE.md §5.2, 06_MODULE_02_SPEC.md §F.1):
- Apertura de mesa: `UPDATE tables ... WHERE estado = 'libre'` condicional.
- Correlativo diario: `INSERT ... ON CONFLICT DO UPDATE` atómico (§D), sin
  bloqueo explícito adicional — ver `_assign_numero_diario`.
- Total de la orden: `SELECT ... FOR UPDATE` sobre la fila de la orden antes
  de recalcular, en la misma transacción que agrega o cancela un ítem — ver
  `_recalculate_total`.
- Cancelación de ítem: `UPDATE ... WHERE estado IN (...)` condicional — un
  segundo intento sobre un ítem ya cancelado/transicionado falla con 409.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.orders.dto import CancelOrderItemInput, CreateOrderInput, CreateOrderItemInput
from gastroerp.application.orders.shared import (
    get_location_in_scope,
    get_modifier_in_company,
    get_order_item_or_404,
    get_order_or_404,
    write_order_audit,
)
from gastroerp.application.products.shared import get_product_or_404
from gastroerp.domain.cancellation_reasons.models import CancellationReason
from gastroerp.domain.errors import ConflictError, NotFoundError, ValidationError
from gastroerp.domain.modifier_groups.models import Modifier
from gastroerp.domain.orders.models import Order, OrderDailyCounter, OrderItem, OrderItemModifier
from gastroerp.domain.products.models import ProductVariant
from gastroerp.domain.tables.models import Table


@dataclass(frozen=True)
class OrderDetail:
    order: Order
    items: list[OrderItem]
    modifier_ids_by_item: dict[uuid.UUID, list[uuid.UUID]]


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

    # order_item_modifiers no guarda un precio propio (decisión de la spec:
    # "sin cambios respecto al diseño original") — se une contra el precio
    # ACTUAL de modifiers.precio_adicional, no un histórico.
    modifiers_stmt = (
        select(func.coalesce(func.sum(OrderItem.cantidad * Modifier.precio_adicional), 0))
        .select_from(OrderItem)
        .join(OrderItemModifier, OrderItemModifier.order_item_id == OrderItem.id)
        .join(Modifier, Modifier.id == OrderItemModifier.modifier_id)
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
        session.add(OrderItemModifier(id=uuid.uuid4(), order_item_id=item.id, modifier_id=modifier.id))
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

    if order.estado_servicio == "anulada":
        raise ValidationError("No se pueden agregar ítems a una orden anulada")

    item = await _insert_item(session, actor, order, data)
    await _recalculate_total(session, order.id)

    await session.commit()
    await session.refresh(item)
    return item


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

    # No se pre-valida `item.estado` con una lectura simple: bajo concurrencia
    # real, esa lectura puede quedar obsoleta entre el SELECT y el UPDATE (el
    # ítem pudo cancelarse desde otra sesión justo en el medio), lo que
    # produciría un 422 en vez del 409 explícito que exige §F.1. El UPDATE
    # condicional es la única fuente de verdad: si no afecta ninguna fila, el
    # ítem no estaba en nuevo/recibido en ESE instante — sin importar si
    # nunca lo estuvo o si otra request lo transicionó primero, el resultado
    # es el mismo conflicto (`is_cancellable_in_simple_flow` documenta y
    # testea la matriz en `domain/orders/transitions.py`, pero no gatilla
    # aquí para no reintroducir la carrera).
    previous_estado = item.estado
    stmt = (
        update(OrderItem)
        .where(OrderItem.id == item.id, OrderItem.estado.in_(("nuevo", "recibido")))
        .values(
            estado="cancelado",
            cancellation_reason_id=reason.id,
            cancelacion_detalle=data.cancelacion_detalle,
            cancelado_en=func.now(),
        )
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError("El ítem no está en un estado cancelable (nuevo o recibido)")

    await session.refresh(item)
    await _recalculate_total(session, order.id)

    await write_order_audit(
        session,
        actor,
        accion="order_item.cancel",
        entidad="order_item",
        entidad_id=item.id,
        valor_anterior={"estado": previous_estado},
        valor_nuevo={
            "estado": "cancelado",
            "cancellation_reason_id": str(reason.id),
            "cancelacion_detalle": data.cancelacion_detalle,
        },
        ip=ip,
    )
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

    modifier_ids_by_item: dict[uuid.UUID, list[uuid.UUID]] = {item.id: [] for item in items}
    if items:
        modifiers_stmt = select(OrderItemModifier).where(
            OrderItemModifier.order_item_id.in_([item.id for item in items])
        )
        for row in (await session.execute(modifiers_stmt)).scalars().all():
            modifier_ids_by_item[row.order_item_id].append(row.modifier_id)

    return OrderDetail(order=order, items=items, modifier_ids_by_item=modifier_ids_by_item)
