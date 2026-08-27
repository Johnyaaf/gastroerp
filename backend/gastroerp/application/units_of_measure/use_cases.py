"""
Casos de uso de unidades de medida (10_MODULE_04_SPEC.md §D, §H).
Company-scoped, mismo patrón que `application/payment_methods/use_cases.py`
para `PaymentMethod` — CRUD estándar sin `location_id`.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.units_of_measure.dto import (
    CreateUnitOfMeasureInput,
    UpdateUnitOfMeasureInput,
)
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import NotFoundError, ValidationError
from gastroerp.domain.units_of_measure.models import UnitOfMeasure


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
            modulo="inventory.units_of_measure",
            entidad="unit_of_measure",
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


async def _get_unit_of_measure_or_404(
    session: AsyncSession, actor: AuthContext, unit_id: uuid.UUID
) -> UnitOfMeasure:
    unit = await session.get(UnitOfMeasure, unit_id)
    if unit is None or unit.company_id != actor.company_id:
        raise NotFoundError("Unidad de medida no encontrada")
    return unit


async def list_units_of_measure(
    session: AsyncSession, actor: AuthContext, *, limit: int, offset: int
) -> tuple[list[UnitOfMeasure], int]:
    base_filter = UnitOfMeasure.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(UnitOfMeasure).where(base_filter))
    ).scalar_one()
    stmt = (
        select(UnitOfMeasure)
        .where(base_filter)
        .order_by(UnitOfMeasure.nombre)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_unit_of_measure(
    session: AsyncSession, actor: AuthContext, data: CreateUnitOfMeasureInput, ip: str | None = None
) -> UnitOfMeasure:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")

    unit = UnitOfMeasure(id=uuid.uuid4(), company_id=actor.company_id, nombre=data.nombre, activo=True)
    session.add(unit)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="unit_of_measure.create",
        entidad_id=unit.id,
        valor_anterior=None,
        valor_nuevo={"nombre": unit.nombre},
        ip=ip,
    )
    await session.commit()
    return unit


async def update_unit_of_measure(
    session: AsyncSession,
    actor: AuthContext,
    unit_id: uuid.UUID,
    data: UpdateUnitOfMeasureInput,
    ip: str | None = None,
) -> UnitOfMeasure:
    unit = await _get_unit_of_measure_or_404(session, actor, unit_id)
    valor_anterior = {"nombre": unit.nombre}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        unit.nombre = data.nombre

    valor_nuevo = {"nombre": unit.nombre}
    await _write_audit(
        session,
        actor,
        accion="unit_of_measure.update",
        entidad_id=unit.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return unit


async def deactivate_unit_of_measure(
    session: AsyncSession, actor: AuthContext, unit_id: uuid.UUID, ip: str | None = None
) -> UnitOfMeasure:
    unit = await _get_unit_of_measure_or_404(session, actor, unit_id)
    unit.activo = False
    await _write_audit(
        session,
        actor,
        accion="unit_of_measure.deactivate",
        entidad_id=unit.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return unit


async def activate_unit_of_measure(
    session: AsyncSession, actor: AuthContext, unit_id: uuid.UUID, ip: str | None = None
) -> UnitOfMeasure:
    unit = await _get_unit_of_measure_or_404(session, actor, unit_id)
    unit.activo = True
    await _write_audit(
        session,
        actor,
        accion="unit_of_measure.activate",
        entidad_id=unit.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return unit
