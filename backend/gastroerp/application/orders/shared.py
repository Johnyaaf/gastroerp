"""Helpers compartidos entre casos de uso de órdenes e ítems de orden."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup
from gastroerp.domain.orders.models import Order, OrderItem
from gastroerp.domain.products.models import ProductModifier


async def get_location_in_scope(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID
) -> Location:
    """
    Empresa distinta -> 404 (nunca se confirma la existencia de un recurso
    ajeno). Misma empresa pero fuera de `user_locations` -> 403 (el recurso
    existe, el usuario no tiene alcance) — mismo criterio ya usado en
    `application/locations/use_cases.py::_assert_gerente_scope`. ADMIN sin
    restricción.
    """
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def get_order_or_404(session: AsyncSession, actor: AuthContext, order_id: uuid.UUID) -> Order:
    order = await session.get(Order, order_id)
    if order is None or order.company_id != actor.company_id:
        raise NotFoundError("Orden no encontrada")
    if not actor.can_access_location(order.location_id):
        raise ForbiddenError("No tiene acceso a este local")
    return order


async def get_order_item_or_404(
    session: AsyncSession, actor: AuthContext, order_id: uuid.UUID, item_id: uuid.UUID
) -> tuple[Order, OrderItem]:
    order = await get_order_or_404(session, actor, order_id)
    item = await session.get(OrderItem, item_id)
    if item is None or item.order_id != order.id:
        raise NotFoundError("Ítem de orden no encontrado")
    return order, item


async def get_modifier_in_company(
    session: AsyncSession, actor: AuthContext, modifier_id: uuid.UUID
) -> Modifier:
    modifier = await session.get(Modifier, modifier_id)
    if modifier is None:
        raise NotFoundError("Modificador no encontrado")
    group = await session.get(ModifierGroup, modifier.modifier_group_id)
    if group is None or group.company_id != actor.company_id:
        raise NotFoundError("Modificador no encontrado")
    return modifier


async def assert_modifier_associated_with_product(
    session: AsyncSession,
    modifier: Modifier,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
) -> None:
    """
    Corrección post-Incremento 1 (06_MODULE_02_SPEC.md §F, §D): no basta con
    que el modificador exista y sea de la misma empresa — debe estar
    realmente asociado al producto (o a la variante específica) del ítem vía
    `product_modifiers`, igual que ya exige la pantalla de Producto del
    Módulo 01. Una asociación con `product_variant_id IS NULL` aplica al
    producto base y a todas sus variantes sin asociación propia.
    """
    filters = [
        ProductModifier.product_id == product_id,
        ProductModifier.modifier_group_id == modifier.modifier_group_id,
    ]
    if product_variant_id is not None:
        filters.append(
            or_(
                ProductModifier.product_variant_id.is_(None),
                ProductModifier.product_variant_id == product_variant_id,
            )
        )
    else:
        filters.append(ProductModifier.product_variant_id.is_(None))

    stmt = select(ProductModifier.id).where(*filters).limit(1)
    exists = (await session.execute(stmt)).scalar_one_or_none()
    if exists is None:
        raise ValidationError(
            "El modificador no está asociado a este producto"
        )


async def write_order_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    entidad: str,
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
            modulo="pos.orders",
            entidad=entidad,
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )
