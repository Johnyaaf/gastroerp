"""
Casos de uso de estaciones de cocina (04_MODULE_01_SPEC.md §D.11).

Nota: §G no lista un endpoint dedicado de desactivación para esta entidad
(a diferencia de locations/categories/tables), así que el toggle de `activo`
se hace vía PATCH, no vía una acción separada.

La validación "no desactivar una estación con productos activos asignados"
(§D.11) quedó diferida en el Incremento 2 (Productos no existía todavía) y
se completa aquí en el Incremento 3.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.kitchen_stations.dto import (
    CreateKitchenStationInput,
    UpdateKitchenStationInput,
)
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.kitchen_stations.models import KitchenStation
from gastroerp.domain.locations.models import Location
from gastroerp.domain.products.models import Product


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
            modulo="core.kitchen_stations",
            entidad="kitchen_station",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _assert_location_in_company(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID
) -> Location:
    """
    Empresa distinta -> 404. Misma empresa pero fuera de `user_locations` ->
    403 (mismo criterio que `application/locations/use_cases.py` y
    `application/orders/shared.py::get_location_in_scope`). ADMIN sin
    restricción. Corrige la misma deuda técnica que `tables`: este módulo
    solo validaba `company_id` hasta ahora.
    """
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def _get_station_or_404(
    session: AsyncSession, actor: AuthContext, station_id: uuid.UUID
) -> KitchenStation:
    station = await session.get(KitchenStation, station_id)
    if station is None:
        raise NotFoundError("Estación de cocina no encontrada")
    await _assert_location_in_company(session, actor, station.location_id)
    return station


async def list_kitchen_stations(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[KitchenStation], int]:
    filters = [Location.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(KitchenStation.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(KitchenStation.location_id == location_id)

    count_stmt = (
        select(func.count())
        .select_from(KitchenStation)
        .join(Location, Location.id == KitchenStation.location_id)
        .where(*filters)
    )
    total = (await session.execute(count_stmt)).scalar_one()

    stmt = (
        select(KitchenStation)
        .join(Location, Location.id == KitchenStation.location_id)
        .where(*filters)
        .order_by(KitchenStation.nombre)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_kitchen_station(
    session: AsyncSession,
    actor: AuthContext,
    data: CreateKitchenStationInput,
    ip: str | None = None,
) -> KitchenStation:
    await _assert_location_in_company(session, actor, data.location_id)
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")

    station = KitchenStation(
        id=uuid.uuid4(), location_id=data.location_id, nombre=data.nombre, activo=True
    )
    session.add(station)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="kitchen_station.create",
        entidad_id=station.id,
        valor_anterior=None,
        valor_nuevo={"nombre": station.nombre},
        ip=ip,
    )
    await session.commit()
    return station


async def update_kitchen_station(
    session: AsyncSession,
    actor: AuthContext,
    station_id: uuid.UUID,
    data: UpdateKitchenStationInput,
    ip: str | None = None,
) -> KitchenStation:
    station = await _get_station_or_404(session, actor, station_id)
    valor_anterior = {"nombre": station.nombre, "activo": station.activo}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        station.nombre = data.nombre
    if data.activo is not None:
        if data.activo is False and station.activo is True:
            active_products_stmt = select(func.count()).select_from(Product).where(
                Product.kitchen_station_id == station.id, Product.activo.is_(True)
            )
            active_products = (await session.execute(active_products_stmt)).scalar_one()
            if active_products > 0:
                raise ValidationError(
                    "Esta estación tiene productos activos asignados, reubíquelos antes "
                    "de desactivarla"
                )
        station.activo = data.activo

    valor_nuevo = {"nombre": station.nombre, "activo": station.activo}
    await _write_audit(
        session,
        actor,
        accion="kitchen_station.update",
        entidad_id=station.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return station
