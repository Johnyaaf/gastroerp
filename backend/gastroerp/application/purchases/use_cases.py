"""
Casos de uso de recepción de compras y devolución a proveedor
(12_MODULE_05_SPEC.md v1.2 §D, §E, §F.1-4, §H, §J, Incrementos 2-3).

Activa por primera vez `ingredient_stocks.costo_promedio_ponderado` (§A) —
hasta el Incremento 2 solo salía stock por consumo (Módulo 04), nunca
entraba por ningún flujo real. `_get_or_create_ingredient_stock_locked`
duplica intencionalmente el helper homónimo de
`application/orders/use_cases.py` (mismo idioma `INSERT ... ON CONFLICT DO
NOTHING` + `SELECT ... FOR UPDATE`, ya usado y probado en Módulo 04) en vez
de importarlo: es una función privada de ese módulo, y tocar un caso de uso
de Módulo 02 ya cerrado está fuera del alcance de este módulo.

`create_purchase` es insert-only (§F.6) — una recepción ya registrada es un
hecho consumado, se corrige con `return_receipt_item` (devolución, §F.3-4,
Incremento 3), nunca editando ni borrando la fila. La devolución tampoco
edita/borra: solo ajusta `stock_actual` e incrementa
`purchase_receipt_items.cantidad_devuelta`, genera un `inventory_movements`
tipo `DEVOLUCION_COMPRA` nuevo (insert-only también) y NO recalcula el CPP
(§F.3: "el costo ya quedó promediado al recibir; una devolución no deshace
un promedio").

Location-scoped, mismo helper de alcance que
`application/purchase_orders/use_cases.py` (empresa distinta -> 404, misma
empresa pero fuera de `user_locations` -> 403, ADMIN sin restricción).

§J v1.2 (2 validaciones agregadas al cerrar el Incremento 2, cerradas
ahora en el Incremento 3): `purchase_order_id`, cuando viene, debe apuntar
a una orden `enviada`/`recibida_parcial` (`_get_purchase_order_in_scope`);
`location_id`/`supplier_id` de la recepción deben coincidir con los de la
orden vinculada (`create_purchase`).
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.purchases.dto import (
    CreatePurchaseInput,
    PurchaseReceiptItemInput,
    ReturnReceiptItemInput,
)
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.ingredients.models import Ingredient, IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement
from gastroerp.domain.locations.models import Location
from gastroerp.domain.purchase_orders.models import PurchaseItem, PurchaseOrder
from gastroerp.domain.purchases.calculations import (
    calculate_purchase_order_receipt_state,
    calculate_weighted_average_cost,
)
from gastroerp.domain.purchases.models import Purchase, PurchaseReceiptItem
from gastroerp.domain.suppliers.models import Supplier


@dataclass(frozen=True)
class PurchaseDetail:
    purchase: Purchase
    items: list[PurchaseReceiptItem]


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


_RECEIVABLE_PURCHASE_ORDER_STATES: frozenset[str] = frozenset({"enviada", "recibida_parcial"})


async def _get_purchase_order_in_scope(
    session: AsyncSession, actor: AuthContext, purchase_order_id: uuid.UUID
) -> PurchaseOrder:
    """§J (v1.2, gaps cerrados en el Incremento 3): la orden vinculada debe
    estar `enviada`/`recibida_parcial` — recibir contra un `borrador` no
    tiene sentido (nunca se le pidió al proveedor), y una orden
    `cancelada`/ya `recibida_completa` no debería aceptar más recepciones
    vinculadas."""
    order = await session.get(PurchaseOrder, purchase_order_id)
    if order is None or order.company_id != actor.company_id:
        raise ValidationError("Orden de compra no encontrada")
    if not actor.can_access_location(order.location_id):
        raise ForbiddenError("No tiene acceso al local de esta orden de compra")
    if order.estado not in _RECEIVABLE_PURCHASE_ORDER_STATES:
        raise ValidationError(
            "Solo se puede recibir contra una orden de compra en estado enviada o "
            "recibida_parcial"
        )
    return order


async def _validate_receipt_items(
    session: AsyncSession, actor: AuthContext, items: list[PurchaseReceiptItemInput]
) -> None:
    if not items:
        raise ValidationError("La recepción debe tener al menos un ítem recibido")
    for item in items:
        if item.cantidad_recibida <= 0:
            raise ValidationError("La cantidad recibida de cada ítem debe ser mayor a 0")
        if item.costo_unitario_real < 0:
            raise ValidationError("El costo unitario real no puede ser negativo")
        ingredient = await session.get(Ingredient, item.ingredient_id)
        if ingredient is None or ingredient.company_id != actor.company_id:
            raise ValidationError("Ingrediente no encontrado")


async def _get_purchase_or_404(
    session: AsyncSession, actor: AuthContext, purchase_id: uuid.UUID
) -> Purchase:
    purchase = await session.get(Purchase, purchase_id)
    if purchase is None or purchase.company_id != actor.company_id:
        raise NotFoundError("Compra no encontrada")
    if not actor.can_access_location(purchase.location_id):
        raise ForbiddenError("No tiene acceso a este local")
    return purchase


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
            modulo="purchasing.purchases",
            entidad="purchase_receipt_item",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_receipt_item_or_404(
    session: AsyncSession, actor: AuthContext, purchase_id: uuid.UUID, receipt_item_id: uuid.UUID
) -> tuple[Purchase, PurchaseReceiptItem]:
    purchase = await _get_purchase_or_404(session, actor, purchase_id)
    receipt_item = await session.get(PurchaseReceiptItem, receipt_item_id)
    if receipt_item is None or receipt_item.purchase_id != purchase.id:
        raise NotFoundError("Ítem de recepción no encontrado")
    return purchase, receipt_item


async def _get_ingredient_stock_locked(
    session: AsyncSession, ingredient_id: uuid.UUID, location_id: uuid.UUID
) -> IngredientStock:
    """Mismo `SELECT ... FOR UPDATE` que `_get_or_create_ingredient_stock_locked`,
    sin el `INSERT ... ON CONFLICT DO NOTHING`: una devolución solo aplica
    sobre un ingrediente que ya recibió stock antes (la fila existe siempre,
    la creó `create_purchase` en su momento)."""
    stock = (
        await session.execute(
            select(IngredientStock)
            .where(
                IngredientStock.ingredient_id == ingredient_id,
                IngredientStock.location_id == location_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if stock is None:
        raise NotFoundError("Stock de este ingrediente no encontrado en este local")
    return stock


async def _get_or_create_ingredient_stock_locked(
    session: AsyncSession, ingredient_id: uuid.UUID, location_id: uuid.UUID
) -> IngredientStock:
    """`INSERT ... ON CONFLICT DO NOTHING` + `SELECT ... FOR UPDATE`, mismo
    idioma que `application/orders/use_cases.py::_get_or_create_ingredient_stock_locked`
    (duplicado a propósito, ver docstring del módulo) — atómico frente a dos
    recepciones concurrentes del mismo ingrediente/local creando la fila a
    la vez."""
    upsert_stmt = (
        pg_insert(IngredientStock)
        .values(
            id=uuid.uuid4(),
            ingredient_id=ingredient_id,
            location_id=location_id,
            stock_actual=Decimal("0"),
            costo_promedio_ponderado=Decimal("0"),
            stock_minimo=Decimal("0"),
        )
        .on_conflict_do_nothing(index_elements=["ingredient_id", "location_id"])
    )
    await session.execute(upsert_stmt)

    locked = (
        await session.execute(
            select(IngredientStock)
            .where(
                IngredientStock.ingredient_id == ingredient_id,
                IngredientStock.location_id == location_id,
            )
            .with_for_update()
        )
    ).scalar_one()
    return locked


async def _recalculate_purchase_order_state(session: AsyncSession, purchase_order_id: uuid.UUID) -> None:
    """§E: automático al registrar una `purchases` con `purchase_order_id`.
    Compara `SUM(cantidad_recibida)` por ingrediente (de TODAS las
    `purchases` ya registradas contra esta orden, no solo la actual) contra
    `cantidad_pedida` de cada `purchase_item`.

    `SELECT ... FOR UPDATE` sobre la orden ANTES de recalcular — mismo
    patrón ya corregido en `application/orders/use_cases.py::_recalculate_estado_servicio`
    para el mismo problema (el estado de un agregado se recalcula desde
    cero a partir de sus hijos, así que dos recepciones concurrentes contra
    la MISMA orden podrían pisarse el estado calculado si ninguna bloquea
    la fila padre mientras lee)."""
    order = (
        await session.execute(
            select(PurchaseOrder).where(PurchaseOrder.id == purchase_order_id).with_for_update()
        )
    ).scalar_one()

    items_stmt = select(PurchaseItem.ingredient_id, PurchaseItem.cantidad_pedida).where(
        PurchaseItem.purchase_order_id == purchase_order_id
    )
    items = list((await session.execute(items_stmt)).all())
    if not items:
        return

    pedida_by_ingredient: dict[uuid.UUID, Decimal] = {}
    for ingredient_id, cantidad_pedida in items:
        pedida_by_ingredient[ingredient_id] = (
            pedida_by_ingredient.get(ingredient_id, Decimal("0")) + cantidad_pedida
        )

    recibida_stmt = (
        select(PurchaseReceiptItem.ingredient_id, func.sum(PurchaseReceiptItem.cantidad_recibida))
        .join(Purchase, Purchase.id == PurchaseReceiptItem.purchase_id)
        .where(Purchase.purchase_order_id == purchase_order_id)
        .group_by(PurchaseReceiptItem.ingredient_id)
    )
    recibida_by_ingredient = {
        ingredient_id: total for ingredient_id, total in (await session.execute(recibida_stmt)).all()
    }

    coverage = [
        (pedida, recibida_by_ingredient.get(ingredient_id, Decimal("0")))
        for ingredient_id, pedida in pedida_by_ingredient.items()
    ]
    order.estado = calculate_purchase_order_receipt_state(coverage)


async def list_purchases(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID | None = None,
    supplier_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Purchase], int]:
    filters = [Purchase.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(Purchase.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(Purchase.location_id == location_id)
    if supplier_id is not None:
        filters.append(Purchase.supplier_id == supplier_id)
    if purchase_order_id is not None:
        filters.append(Purchase.purchase_order_id == purchase_order_id)

    total = (
        await session.execute(select(func.count()).select_from(Purchase).where(*filters))
    ).scalar_one()
    stmt = (
        select(Purchase)
        .where(*filters)
        .order_by(Purchase.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_purchase_detail(
    session: AsyncSession, actor: AuthContext, purchase_id: uuid.UUID
) -> PurchaseDetail:
    purchase = await _get_purchase_or_404(session, actor, purchase_id)
    items_stmt = (
        select(PurchaseReceiptItem)
        .where(PurchaseReceiptItem.purchase_id == purchase.id)
        .order_by(PurchaseReceiptItem.created_at)
    )
    items = list((await session.execute(items_stmt)).scalars().all())
    return PurchaseDetail(purchase=purchase, items=items)


async def create_purchase(
    session: AsyncSession, actor: AuthContext, data: CreatePurchaseInput, ip: str | None = None
) -> PurchaseDetail:
    await _assert_location_in_company(session, actor, data.location_id)
    await _validate_supplier(session, actor, data.supplier_id)
    if data.purchase_order_id is not None:
        linked_order = await _get_purchase_order_in_scope(session, actor, data.purchase_order_id)
        # §J (v1.2, gap cerrado en el Incremento 3): el vínculo pierde
        # sentido si el local o el proveedor de la recepción no son los
        # mismos que los de la orden original.
        if linked_order.location_id != data.location_id or linked_order.supplier_id != data.supplier_id:
            raise ValidationError(
                "El local y el proveedor de la recepción deben coincidir con los de la "
                "orden de compra vinculada"
            )
    await _validate_receipt_items(session, actor, data.items)

    purchase = Purchase(
        id=uuid.uuid4(),
        purchase_order_id=data.purchase_order_id,
        company_id=actor.company_id,
        location_id=data.location_id,
        supplier_id=data.supplier_id,
        usuario_id=actor.user_id,
        fecha=data.fecha,
        numero_documento=data.numero_documento,
    )
    session.add(purchase)
    await session.flush()

    receipt_items: list[PurchaseReceiptItem] = []
    for item in data.items:
        # §F.1: SELECT FOR UPDATE sobre ingredient_stocks, mismo patrón de
        # concurrencia ya corregido en Módulos 02/03 — evita que dos
        # recepciones simultáneas del mismo ingrediente/local pierdan una
        # actualización de stock_actual/costo_promedio_ponderado.
        stock = await _get_or_create_ingredient_stock_locked(
            session, item.ingredient_id, data.location_id
        )
        stock_anterior = stock.stock_actual
        cpp_anterior = stock.costo_promedio_ponderado

        nuevo_cpp = calculate_weighted_average_cost(
            stock_anterior=stock_anterior,
            cpp_anterior=cpp_anterior,
            cantidad_recibida=item.cantidad_recibida,
            costo_unitario_real=item.costo_unitario_real,
        )
        stock_posterior = stock_anterior + item.cantidad_recibida
        stock.stock_actual = stock_posterior
        stock.costo_promedio_ponderado = nuevo_cpp

        receipt_item = PurchaseReceiptItem(
            id=uuid.uuid4(),
            purchase_id=purchase.id,
            ingredient_id=item.ingredient_id,
            cantidad_recibida=item.cantidad_recibida,
            costo_unitario_real=item.costo_unitario_real,
            cantidad_devuelta=Decimal("0"),
        )
        session.add(receipt_item)
        await session.flush()

        session.add(
            InventoryMovement(
                id=uuid.uuid4(),
                ingredient_stock_id=stock.id,
                tipo="COMPRA",
                purchase_receipt_item_id=receipt_item.id,
                cantidad=item.cantidad_recibida,
                costo_unitario=item.costo_unitario_real,
                stock_anterior=stock_anterior,
                stock_posterior=stock_posterior,
                usuario_id=actor.user_id,
            )
        )
        receipt_items.append(receipt_item)

    await session.flush()

    if data.purchase_order_id is not None:
        await _recalculate_purchase_order_state(session, data.purchase_order_id)

    # §I: la recepción normal no se audita como evento separado — el propio
    # `inventory_movements` tipo COMPRA ya es su registro (a diferencia de
    # `purchase_orders.cancel`/la devolución, Incremento 3, que sí lo hacen).
    await session.commit()
    return PurchaseDetail(purchase=purchase, items=receipt_items)


async def return_receipt_item(
    session: AsyncSession,
    actor: AuthContext,
    purchase_id: uuid.UUID,
    receipt_item_id: uuid.UUID,
    data: ReturnReceiptItemInput,
    ip: str | None = None,
) -> PurchaseReceiptItem:
    """Devolución a proveedor (§F.3-4, §I, Incremento 3) — acción sensible,
    siempre auditada. Genera un `inventory_movements` tipo
    `DEVOLUCION_COMPRA` nuevo (insert-only, nunca edita el `COMPRA`
    original), decrementa `stock_actual` y acumula
    `purchase_receipt_items.cantidad_devuelta`. El CPP **no** se recalcula
    (§F.3: el costo ya quedó promediado al recibir, una devolución no
    deshace un promedio).

    `SELECT ... FOR UPDATE` sobre el propio `purchase_receipt_item` (no solo
    sobre `ingredient_stocks`, ya cubierto por `_get_ingredient_stock_locked`):
    dos devoluciones concurrentes sobre la MISMA línea recibida deben
    serializarse para que la validación de `cantidad_devuelta` acumulada
    contra `cantidad_recibida` (§J) lea siempre el valor real, nunca uno
    perdido por una carrera "leer -> validar -> escribir" sin bloqueo.
    """
    purchase, _ = await _get_receipt_item_or_404(session, actor, purchase_id, receipt_item_id)

    if data.cantidad_devuelta <= 0:
        raise ValidationError("La cantidad a devolver debe ser mayor a 0")
    if not data.motivo.strip():
        raise ValidationError("El motivo de la devolución es obligatorio")

    locked_receipt_item = (
        await session.execute(
            select(PurchaseReceiptItem)
            .where(PurchaseReceiptItem.id == receipt_item_id)
            .with_for_update()
        )
    ).scalar_one()

    disponible = locked_receipt_item.cantidad_recibida - locked_receipt_item.cantidad_devuelta
    if data.cantidad_devuelta > disponible:
        raise ValidationError(
            f"No se puede devolver más de la cantidad disponible neta ({disponible})"
        )

    stock = await _get_ingredient_stock_locked(
        session, locked_receipt_item.ingredient_id, purchase.location_id
    )
    stock_anterior = stock.stock_actual
    stock_posterior = stock_anterior - data.cantidad_devuelta
    stock.stock_actual = stock_posterior
    # §F.3: el CPP NO se recalcula al devolver — solo se ajusta stock_actual.

    cantidad_devuelta_anterior = locked_receipt_item.cantidad_devuelta
    locked_receipt_item.cantidad_devuelta = cantidad_devuelta_anterior + data.cantidad_devuelta

    session.add(
        InventoryMovement(
            id=uuid.uuid4(),
            ingredient_stock_id=stock.id,
            tipo="DEVOLUCION_COMPRA",
            purchase_receipt_item_id=locked_receipt_item.id,
            cantidad=data.cantidad_devuelta,
            costo_unitario=locked_receipt_item.costo_unitario_real,
            stock_anterior=stock_anterior,
            stock_posterior=stock_posterior,
            usuario_id=actor.user_id,
            observacion=data.motivo,
        )
    )

    await _write_audit(
        session,
        actor,
        accion="purchase_receipt_item.return",
        entidad_id=locked_receipt_item.id,
        valor_anterior={"cantidad_devuelta": str(cantidad_devuelta_anterior)},
        valor_nuevo={
            "cantidad_devuelta": str(locked_receipt_item.cantidad_devuelta),
            "cantidad_devuelta_ahora": str(data.cantidad_devuelta),
            "motivo": data.motivo,
        },
        ip=ip,
    )
    await session.commit()
    return locked_receipt_item
