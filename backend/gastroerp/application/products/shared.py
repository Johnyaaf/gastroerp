"""Helpers compartidos entre casos de uso de productos, variantes y sus modificadores."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import NotFoundError
from gastroerp.domain.kitchen_stations.models import KitchenStation
from gastroerp.domain.locations.models import Location
from gastroerp.domain.products.models import Product


async def get_product_or_404(
    session: AsyncSession, actor: AuthContext, product_id: uuid.UUID
) -> Product:
    product = await session.get(Product, product_id)
    if product is None or product.company_id != actor.company_id:
        raise NotFoundError("Producto no encontrado")
    return product


async def assert_kitchen_station_in_company(
    session: AsyncSession, actor: AuthContext, kitchen_station_id: uuid.UUID
) -> KitchenStation:
    station = await session.get(KitchenStation, kitchen_station_id)
    if station is None:
        raise NotFoundError("Estación de cocina no encontrada")
    location = await session.get(Location, station.location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Estación de cocina no encontrada")
    return station


async def write_product_audit(
    session: AsyncSession,
    actor: AuthContext,
    *,
    accion: str,
    entidad: str = "product",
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
            modulo="core.products",
            entidad=entidad,
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )
