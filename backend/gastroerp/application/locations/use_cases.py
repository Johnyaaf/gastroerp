"""
Casos de uso de locales (04_MODULE_01_SPEC.md §D.3, §F.2).

GERENTE tiene solo lectura, y únicamente de sus locales autorizados
(`user_locations`, ver Incremento 1). ADMIN administra todos los locales de
su empresa. Ningún otro rol tiene acceso (no está en la matriz de permisos).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.locations.dto import CreateLocationInput, UpdateLocationInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.locations.models import Location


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
            modulo="core.locations",
            entidad="location",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


def _assert_gerente_scope(actor: AuthContext, location_id: uuid.UUID) -> None:
    if actor.is_admin:
        return
    if location_id in actor.location_ids:
        return
    raise ForbiddenError("No tiene acceso a este local")


async def list_locations(
    session: AsyncSession,
    actor: AuthContext,
    *,
    limit: int,
    offset: int,
    activo: bool | None = None,
) -> tuple[list[Location], int]:
    filters = [Location.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(Location.id.in_(actor.location_ids))
    if activo is not None:
        filters.append(Location.activo == activo)

    total = (
        await session.execute(select(func.count()).select_from(Location).where(*filters))
    ).scalar_one()

    stmt = select(Location).where(*filters).order_by(Location.nombre).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return list(result.scalars().all()), total


async def get_location(session: AsyncSession, actor: AuthContext, location_id: uuid.UUID) -> Location:
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    _assert_gerente_scope(actor, location.id)
    return location


async def _assert_unique_name(
    session: AsyncSession, actor: AuthContext, nombre: str, exclude_id: uuid.UUID | None = None
) -> None:
    stmt = select(Location).where(
        Location.company_id == actor.company_id, Location.nombre == nombre
    )
    if exclude_id is not None:
        stmt = stmt.where(Location.id != exclude_id)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("Ya existe un local con ese nombre en esta empresa")


async def create_location(
    session: AsyncSession, actor: AuthContext, data: CreateLocationInput, ip: str | None = None
) -> Location:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    await _assert_unique_name(session, actor, data.nombre)

    location = Location(
        id=uuid.uuid4(),
        company_id=actor.company_id,
        nombre=data.nombre,
        direccion=data.direccion,
        moneda=data.moneda,
        zona_horaria=data.zona_horaria,
        activo=True,
    )
    session.add(location)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="location.create",
        entidad_id=location.id,
        valor_anterior=None,
        valor_nuevo={"nombre": location.nombre, "direccion": location.direccion},
        ip=ip,
    )
    await session.commit()
    return location


async def update_location(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID,
    data: UpdateLocationInput,
    ip: str | None = None,
) -> Location:
    location = await get_location(session, actor, location_id)
    valor_anterior = {"nombre": location.nombre, "direccion": location.direccion}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        await _assert_unique_name(session, actor, data.nombre, exclude_id=location.id)
        location.nombre = data.nombre

    if data.direccion is not None:
        location.direccion = data.direccion
    if data.moneda is not None:
        location.moneda = data.moneda
    if data.zona_horaria is not None:
        location.zona_horaria = data.zona_horaria

    valor_nuevo = {"nombre": location.nombre, "direccion": location.direccion}
    await _write_audit(
        session,
        actor,
        accion="location.update",
        entidad_id=location.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return location


async def deactivate_location(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID, ip: str | None = None
) -> Location:
    location = await get_location(session, actor, location_id)

    if location.activo:
        active_count_stmt = select(func.count()).select_from(Location).where(
            Location.company_id == actor.company_id, Location.activo.is_(True)
        )
        active_count = (await session.execute(active_count_stmt)).scalar_one()
        if active_count <= 1:
            raise ValidationError("Debe existir al menos un local activo")

    location.activo = False
    await _write_audit(
        session,
        actor,
        accion="location.deactivate",
        entidad_id=location.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return location


async def activate_location(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID, ip: str | None = None
) -> Location:
    location = await get_location(session, actor, location_id)
    location.activo = True
    await _write_audit(
        session,
        actor,
        accion="location.activate",
        entidad_id=location.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return location
