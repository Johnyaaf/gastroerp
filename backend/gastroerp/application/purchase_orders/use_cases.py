"""
Casos de uso de órdenes de compra / ítems de orden de compra
(12_MODULE_05_SPEC.md v1.0 §D, §E, §H, Incremento 1).

Location-scoped (§D2, mismo criterio y mismo helper de alcance que
`application/kitchen_stations/use_cases.py`/`application/orders/shared.py`):
empresa distinta -> 404, misma empresa pero fuera de `user_locations` ->
403, ADMIN sin restricción. `supplier_id` se valida contra la misma
empresa (`suppliers` es company-scoped).

Transiciones (§E, ver `domain/purchase_orders/transitions.py` para la
matriz completa, incluidos los 2 estados todavía inalcanzables en este
incremento):
- Editar ítems (`update_purchase_order`): solo en `borrador`. Usa
  `SELECT ... FOR UPDATE` + chequeo del estado observado bajo el lock,
  mismo patrón que `application/orders/use_cases.py::cancel_order` (una
  mutación de varias filas — header + reemplazo completo de
  `purchase_items` — no encaja en un `UPDATE` condicional de una sola
  columna como si fuera un flip de estado simple).
- `send_purchase_order`/`cancel_purchase_order`: flip de estado simple,
  `UPDATE ... WHERE estado IN (...)` condicional, mismo patrón que
  `send_to_kitchen`/`cancel_item` — el `rowcount` decide entre éxito y
  `ConflictError` (409), sin lock explícito ni chequeo previo separado.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.purchase_orders.dto import (
    CreatePurchaseOrderInput,
    PurchaseItemInput,
    UpdatePurchaseOrderInput,
)
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.ingredients.models import Ingredient
from gastroerp.domain.locations.models import Location
from gastroerp.domain.purchase_orders.models import PurchaseItem, PurchaseOrder
from gastroerp.domain.purchase_orders.transitions import (
    CANCELLABLE_PURCHASE_ORDER_STATES,
    is_purchase_order_editable,
)
from gastroerp.domain.suppliers.models import Supplier


@dataclass(frozen=True)
class PurchaseOrderDetail:
    order: PurchaseOrder
    items: list[PurchaseItem]


async def _write_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    entidad_id: uuid.UUID,
    valor_anterior: dict | None,
    valor_nuevo: dict | None,
    ip: str | None,
) -> None:
    session.add(
        AuditLog(
            id=uuid.uuid4(),
            company_id=actor.company_id,
            usuario_id=actor.user_id,
            accion=accion,
            modulo="purchasing.purchase_orders",
            entidad="purchase_order",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _assert_location_in_company(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID
) -> Location:
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def _validate_supplier(
    session: AsyncSession, actor: AuthContext, supplier_id: uuid.UUID
) -> Supplier:
    supplier = await session.get(Supplier, supplier_id)
    if supplier is None or supplier.company_id != actor.company_id:
        raise ValidationError("Proveedor no encontrado")
    return supplier


async def _validate_items(
    session: AsyncSession, actor: AuthContext, items: list[PurchaseItemInput]
) -> None:
    for item in items:
        if item.cantidad_pedida <= 0:
            raise ValidationError("La cantidad pedida de cada ítem debe ser mayor a 0")
        if item.costo_unitario_estimado < 0:
            raise ValidationError("El costo unitario estimado no puede ser negativo")
        ingredient = await session.get(Ingredient, item.ingredient_id)
        if ingredient is None or ingredient.company_id != actor.company_id:
            raise ValidationError("Ingrediente no encontrado")


async def _get_purchase_order_or_404(
    session: AsyncSession, actor: AuthContext, purchase_order_id: uuid.UUID
) -> PurchaseOrder:
    order = await session.get(PurchaseOrder, purchase_order_id)
    if order is None or order.company_id != actor.company_id:
        raise NotFoundError("Orden de compra no encontrada")
    if not actor.can_access_location(order.location_id):
        raise ForbiddenError("No tiene acceso a este local")
    return order


def _items_snapshot(items: list[PurchaseItem]) -> list[dict]:
    return [
        {
            "ingredient_id": str(item.ingredient_id),
            "cantidad_pedida": str(item.cantidad_pedida),
            "costo_unitario_estimado": str(item.costo_unitario_estimado),
        }
        for item in items
    ]


async def list_purchase_orders(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID | None = None,
    estado: str | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[PurchaseOrder], int]:
    filters = [PurchaseOrder.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(PurchaseOrder.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(PurchaseOrder.location_id == location_id)
    if estado is not None:
        filters.append(PurchaseOrder.estado == estado)

    total = (
        await session.execute(select(func.count()).select_from(PurchaseOrder).where(*filters))
    ).scalar_one()
    stmt = (
        select(PurchaseOrder)
        .where(*filters)
        .order_by(PurchaseOrder.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_purchase_order(
    session: AsyncSession, actor: AuthContext, purchase_order_id: uuid.UUID
) -> PurchaseOrder:
    return await _get_purchase_order_or_404(session, actor, purchase_order_id)


async def get_purchase_order_detail(
    session: AsyncSession, actor: AuthContext, purchase_order_id: uuid.UUID
) -> PurchaseOrderDetail:
    order = await _get_purchase_order_or_404(session, actor, purchase_order_id)
    items_stmt = (
        select(PurchaseItem)
        .where(PurchaseItem.purchase_order_id == order.id)
        .order_by(PurchaseItem.created_at)
    )
    items = list((await session.execute(items_stmt)).scalars().all())
    return PurchaseOrderDetail(order=order, items=items)


async def create_purchase_order(
    session: AsyncSession, actor: AuthContext, data: CreatePurchaseOrderInput, ip: str | None = None
) -> PurchaseOrderDetail:
    await _assert_location_in_company(session, actor, data.location_id)
    await _validate_supplier(session, actor, data.supplier_id)
    await _validate_items(session, actor, data.items)

    order = PurchaseOrder(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        location_id=data.location_id,
        supplier_id=data.supplier_id,
        usuario_id=actor.user_id,
        estado="borrador",
        fecha=data.fecha,
    )
    session.add(order)
    await session.flush()

    items: list[PurchaseItem] = []
    for item in data.items:
        purchase_item = PurchaseItem(
            id=uuid.uuid4(),
            purchase_order_id=order.id,
            ingredient_id=item.ingredient_id,
            cantidad_pedida=item.cantidad_pedida,
            costo_unitario_estimado=item.costo_unitario_estimado,
        )
        session.add(purchase_item)
        items.append(purchase_item)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="purchase_order.create",
        entidad_id=order.id,
        valor_anterior=None,
        valor_nuevo={
            "location_id": str(order.location_id),
            "supplier_id": str(order.supplier_id),
            "fecha": order.fecha.isoformat(),
            "items": _items_snapshot(items),
        },
        ip=ip,
    )
    await session.commit()
    return PurchaseOrderDetail(order=order, items=items)


async def update_purchase_order(
    session: AsyncSession,
    actor: AuthContext,
    purchase_order_id: uuid.UUID,
    data: UpdatePurchaseOrderInput,
    ip: str | None = None,
) -> PurchaseOrderDetail:
    """"Editar" (§E, §H): solo permitido en `borrador`. `SELECT ... FOR
    UPDATE` + chequeo bajo el lock (ver docstring del módulo) — evita que
    una orden pase a `enviada` justo entre el chequeo y el reemplazo de
    ítems."""
    order = await _get_purchase_order_or_404(session, actor, purchase_order_id)

    locked_order = (
        await session.execute(
            select(PurchaseOrder).where(PurchaseOrder.id == order.id).with_for_update()
        )
    ).scalar_one()

    if not is_purchase_order_editable(locked_order.estado):
        raise ConflictError(
            "Solo se pueden editar los ítems de una orden de compra en borrador"
        )

    valor_anterior: dict = {
        "supplier_id": str(locked_order.supplier_id),
        "fecha": locked_order.fecha.isoformat(),
    }

    if data.supplier_id is not None:
        await _validate_supplier(session, actor, data.supplier_id)
        locked_order.supplier_id = data.supplier_id
    if data.fecha is not None:
        locked_order.fecha = data.fecha

    items: list[PurchaseItem]
    if data.items is not None:
        await _validate_items(session, actor, data.items)
        await session.execute(
            delete(PurchaseItem).where(PurchaseItem.purchase_order_id == locked_order.id)
        )
        items = []
        for item in data.items:
            purchase_item = PurchaseItem(
                id=uuid.uuid4(),
                purchase_order_id=locked_order.id,
                ingredient_id=item.ingredient_id,
                cantidad_pedida=item.cantidad_pedida,
                costo_unitario_estimado=item.costo_unitario_estimado,
            )
            session.add(purchase_item)
            items.append(purchase_item)
        await session.flush()
    else:
        items_stmt = select(PurchaseItem).where(
            PurchaseItem.purchase_order_id == locked_order.id
        ).order_by(PurchaseItem.created_at)
        items = list((await session.execute(items_stmt)).scalars().all())

    # `updated_at` tiene `onupdate=func.now()` — cualquier UPDATE real sobre
    # esta fila (ej. solo `supplier_id`/`fecha`, sin tocar `items`) deja ese
    # atributo "expirado" en memoria tras el flush; sin este refresh
    # explícito, leerlo recién en la capa API (`PurchaseOrderResponse.from_model`)
    # dispara un lazy-load fuera del contexto async correcto (`MissingGreenlet`)
    # — mismo motivo por el que `cancel_order`/`send_to_kitchen` ya refrescan
    # after su propio UPDATE condicional.
    await session.flush()
    await session.refresh(locked_order)

    valor_nuevo: dict = {
        "supplier_id": str(locked_order.supplier_id),
        "fecha": locked_order.fecha.isoformat(),
        "items": _items_snapshot(items),
    }
    await _write_audit(
        session,
        actor,
        accion="purchase_order.update",
        entidad_id=locked_order.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return PurchaseOrderDetail(order=locked_order, items=items)


async def send_purchase_order(
    session: AsyncSession, actor: AuthContext, purchase_order_id: uuid.UUID, ip: str | None = None
) -> PurchaseOrderDetail:
    order = await _get_purchase_order_or_404(session, actor, purchase_order_id)

    stmt = (
        update(PurchaseOrder)
        .where(PurchaseOrder.id == order.id, PurchaseOrder.estado == "borrador")
        .values(estado="enviada")
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError("La orden de compra no está en borrador, no se puede enviar")

    await session.refresh(order)

    await _write_audit(
        session,
        actor,
        accion="purchase_order.send",
        entidad_id=order.id,
        valor_anterior={"estado": "borrador"},
        valor_nuevo={"estado": "enviada"},
        ip=ip,
    )
    await session.commit()
    return await get_purchase_order_detail(session, actor, order.id)


async def cancel_purchase_order(
    session: AsyncSession, actor: AuthContext, purchase_order_id: uuid.UUID, ip: str | None = None
) -> PurchaseOrderDetail:
    order = await _get_purchase_order_or_404(session, actor, purchase_order_id)
    observed_estado = order.estado

    stmt = (
        update(PurchaseOrder)
        .where(
            PurchaseOrder.id == order.id,
            PurchaseOrder.estado.in_(CANCELLABLE_PURCHASE_ORDER_STATES),
        )
        .values(estado="cancelada")
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError(
            "La orden de compra no está en un estado que permita cancelarla "
            "(solo borrador o enviada)"
        )

    await session.refresh(order)

    await _write_audit(
        session,
        actor,
        accion="purchase_order.cancel",
        entidad_id=order.id,
        valor_anterior={"estado": observed_estado},
        valor_nuevo={"estado": "cancelada"},
        ip=ip,
    )
    await session.commit()
    return await get_purchase_order_detail(session, actor, order.id)
