"""Casos de uso de mesas (04_MODULE_01_SPEC.md §D.10, §F, §K)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.tables.dto import CreateTableInput, UpdateTableInput
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.tables.models import Table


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
            modulo="core.tables",
            entidad="table",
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
    Empresa distinta -> 404 (nunca se confirma la existencia de un recurso
    ajeno). Misma empresa pero fuera de `user_locations` -> 403 (el local
    existe, el usuario no tiene alcance) — mismo criterio ya usado en
    `application/locations/use_cases.py::_assert_gerente_scope` y en
    `application/orders/shared.py::get_location_in_scope`. ADMIN sin
    restricción. Corrige una deuda técnica: hasta ahora este módulo solo
    validaba `company_id`, contradiciendo 02_ARCHITECTURE.md ("Aislamiento
    por local vía user_locations").
    """
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def _get_table_or_404(session: AsyncSession, actor: AuthContext, table_id: uuid.UUID) -> Table:
    table = await session.get(Table, table_id)
    if table is None:
        raise NotFoundError("Mesa no encontrada")
    await _assert_location_in_company(session, actor, table.location_id)
    return table


async def list_tables(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Table], int]:
    filters = [Location.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(Table.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(Table.location_id == location_id)

    count_stmt = (
        select(func.count())
        .select_from(Table)
        .join(Location, Location.id == Table.location_id)
        .where(*filters)
    )
    total = (await session.execute(count_stmt)).scalar_one()

    stmt = (
        select(Table)
        .join(Location, Location.id == Table.location_id)
        .where(*filters)
        .order_by(Table.numero)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def get_table(session: AsyncSession, actor: AuthContext, table_id: uuid.UUID) -> Table:
    return await _get_table_or_404(session, actor, table_id)


async def _assert_unique_numero(
    session: AsyncSession, location_id: uuid.UUID, numero: int, exclude_id: uuid.UUID | None
) -> None:
    stmt = select(Table).where(Table.location_id == location_id, Table.numero == numero)
    if exclude_id is not None:
        stmt = stmt.where(Table.id != exclude_id)
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("Ya existe una mesa con ese número en este local")


async def create_table(
    session: AsyncSession, actor: AuthContext, data: CreateTableInput, ip: str | None = None
) -> Table:
    await _assert_location_in_company(session, actor, data.location_id)
    if data.capacidad <= 0:
        raise ValidationError("La capacidad debe ser mayor a 0")
    await _assert_unique_numero(session, data.location_id, data.numero, exclude_id=None)

    table = Table(
        id=uuid.uuid4(),
        location_id=data.location_id,
        numero=data.numero,
        nombre=data.nombre,
        zona=data.zona,
        capacidad=data.capacidad,
        posicion_x=data.posicion_x,
        posicion_y=data.posicion_y,
        estado="libre",
        activo=True,
    )
    session.add(table)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="table.create",
        entidad_id=table.id,
        valor_anterior=None,
        valor_nuevo={"numero": table.numero, "location_id": str(table.location_id)},
        ip=ip,
    )
    await session.commit()
    return table


async def update_table(
    session: AsyncSession,
    actor: AuthContext,
    table_id: uuid.UUID,
    data: UpdateTableInput,
    ip: str | None = None,
) -> Table:
    table = await _get_table_or_404(session, actor, table_id)
    valor_anterior = {"numero": table.numero, "capacidad": table.capacidad}

    if data.numero is not None:
        await _assert_unique_numero(session, table.location_id, data.numero, exclude_id=table.id)
        table.numero = data.numero
    if data.capacidad is not None:
        if data.capacidad <= 0:
            raise ValidationError("La capacidad debe ser mayor a 0")
        table.capacidad = data.capacidad
    if data.nombre is not None:
        table.nombre = data.nombre
    if data.zona is not None:
        table.zona = data.zona
    if data.posicion_x is not None:
        table.posicion_x = data.posicion_x
    if data.posicion_y is not None:
        table.posicion_y = data.posicion_y

    valor_nuevo = {"numero": table.numero, "capacidad": table.capacidad}
    await _write_audit(
        session,
        actor,
        accion="table.update",
        entidad_id=table.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return table


async def deactivate_table(
    session: AsyncSession, actor: AuthContext, table_id: uuid.UUID, ip: str | None = None
) -> Table:
    table = await _get_table_or_404(session, actor, table_id)
    table.activo = False
    await _write_audit(
        session,
        actor,
        accion="table.deactivate",
        entidad_id=table.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return table


async def activate_table(
    session: AsyncSession, actor: AuthContext, table_id: uuid.UUID, ip: str | None = None
) -> Table:
    table = await _get_table_or_404(session, actor, table_id)
    table.activo = True
    await _write_audit(
        session,
        actor,
        accion="table.activate",
        entidad_id=table.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return table
