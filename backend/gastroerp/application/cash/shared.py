"""Helpers compartidos entre casos de uso de Caja."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.cash.models import CashRegister, CashSession
from gastroerp.domain.errors import ForbiddenError, NotFoundError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.orders.models import Order


async def get_location_in_scope(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID
) -> Location:
    """Empresa distinta -> 404. Misma empresa pero fuera de `user_locations`
    -> 403. ADMIN sin restricción — mismo criterio que
    `application/tables/use_cases.py::_assert_location_in_company` (cada
    módulo repite este helper localmente, mismo patrón ya establecido en
    tables/kitchen_stations/orders en vez de compartir uno cruzado)."""
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def get_cash_register_in_scope(
    session: AsyncSession, actor: AuthContext, cash_register_id: uuid.UUID
) -> CashRegister:
    """Empresa distinta -> 404 (nunca se confirma la existencia de un recurso
    ajeno). Misma empresa pero fuera de `user_locations` -> 403. ADMIN sin
    restricción — mismo criterio que `application/orders/shared.py::get_location_in_scope`."""
    register = await session.get(CashRegister, cash_register_id)
    if register is None or register.company_id != actor.company_id:
        raise NotFoundError("Caja no encontrada")
    if not actor.can_access_location(register.location_id):
        raise ForbiddenError("No tiene acceso a este local")
    return register


async def get_cash_session_or_404(
    session: AsyncSession, actor: AuthContext, cash_session_id: uuid.UUID
) -> CashSession:
    """`cash_sessions` no tiene `company_id`/`location_id` propios — el
    aislamiento se resuelve vía su `cash_register` (mismo patrón que
    `order_items` vía `orders`)."""
    cash_session = await session.get(CashSession, cash_session_id)
    if cash_session is None:
        raise NotFoundError("Turno de caja no encontrado")
    register = await session.get(CashRegister, cash_session.cash_register_id)
    if register is None or register.company_id != actor.company_id:
        raise NotFoundError("Turno de caja no encontrado")
    if not actor.can_access_location(register.location_id):
        raise ForbiddenError("No tiene acceso a este local")
    return cash_session


async def get_order_or_404(session: AsyncSession, actor: AuthContext, order_id: uuid.UUID) -> Order:
    """Mismo criterio que `application/orders/shared.py::get_order_or_404`
    (copia local, mismo patrón de duplicación deliberada del módulo)."""
    order = await session.get(Order, order_id)
    if order is None or order.company_id != actor.company_id:
        raise NotFoundError("Orden no encontrada")
    if not actor.can_access_location(order.location_id):
        raise ForbiddenError("No tiene acceso a este local")
    return order


async def write_cash_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    modulo: str,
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
            modulo=modulo,
            entidad=entidad,
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )
