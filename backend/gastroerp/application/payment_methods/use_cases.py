"""
Casos de uso de medios de pago y terminales (04_MODULE_01_SPEC.md §D.12).

`payment_methods` es company-scoped (ver nota de diseño en
domain/payment_methods/models.py); `pos_terminals` es location-scoped.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.payment_methods.dto import (
    CreatePaymentMethodInput,
    CreatePosTerminalInput,
    UpdatePaymentMethodInput,
    UpdatePosTerminalInput,
)
from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from gastroerp.domain.locations.models import Location
from gastroerp.domain.payment_methods.models import PaymentMethod, PosTerminal

VALID_TIPOS = frozenset({"efectivo", "tarjeta", "transferencia", "otro"})


async def _write_audit(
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
            modulo="core.payment_methods",
            entidad=entidad,
            entidad_id=entidad_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            ip=ip,
        )
    )


# --------------------------------------------------------------------------
# Payment methods
# --------------------------------------------------------------------------


async def _get_payment_method_or_404(
    session: AsyncSession, actor: AuthContext, payment_method_id: uuid.UUID
) -> PaymentMethod:
    pm = await session.get(PaymentMethod, payment_method_id)
    if pm is None or pm.company_id != actor.company_id:
        raise NotFoundError("Medio de pago no encontrado")
    return pm


async def list_payment_methods(
    session: AsyncSession, actor: AuthContext, *, limit: int, offset: int
) -> tuple[list[PaymentMethod], int]:
    base_filter = PaymentMethod.company_id == actor.company_id
    total = (
        await session.execute(select(func.count()).select_from(PaymentMethod).where(base_filter))
    ).scalar_one()
    stmt = (
        select(PaymentMethod)
        .where(base_filter)
        .order_by(PaymentMethod.nombre)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_payment_method(
    session: AsyncSession,
    actor: AuthContext,
    data: CreatePaymentMethodInput,
    ip: str | None = None,
) -> PaymentMethod:
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")
    if data.tipo not in VALID_TIPOS:
        raise ValidationError(f"Tipo inválido. Valores permitidos: {sorted(VALID_TIPOS)}")

    pm = PaymentMethod(
        id=uuid.uuid4(), company_id=actor.company_id, nombre=data.nombre, tipo=data.tipo, activo=True
    )
    session.add(pm)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="payment_method.create",
        entidad="payment_method",
        entidad_id=pm.id,
        valor_anterior=None,
        valor_nuevo={"nombre": pm.nombre, "tipo": pm.tipo},
        ip=ip,
    )
    await session.commit()
    return pm


async def update_payment_method(
    session: AsyncSession,
    actor: AuthContext,
    payment_method_id: uuid.UUID,
    data: UpdatePaymentMethodInput,
    ip: str | None = None,
) -> PaymentMethod:
    pm = await _get_payment_method_or_404(session, actor, payment_method_id)
    valor_anterior = {"nombre": pm.nombre, "tipo": pm.tipo}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        pm.nombre = data.nombre
    if data.tipo is not None:
        if data.tipo not in VALID_TIPOS:
            raise ValidationError(f"Tipo inválido. Valores permitidos: {sorted(VALID_TIPOS)}")
        pm.tipo = data.tipo

    valor_nuevo = {"nombre": pm.nombre, "tipo": pm.tipo}
    await _write_audit(
        session,
        actor,
        accion="payment_method.update",
        entidad="payment_method",
        entidad_id=pm.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return pm


async def deactivate_payment_method(
    session: AsyncSession, actor: AuthContext, payment_method_id: uuid.UUID, ip: str | None = None
) -> PaymentMethod:
    pm = await _get_payment_method_or_404(session, actor, payment_method_id)

    if pm.activo:
        active_count_stmt = select(func.count()).select_from(PaymentMethod).where(
            PaymentMethod.company_id == actor.company_id, PaymentMethod.activo.is_(True)
        )
        active_count = (await session.execute(active_count_stmt)).scalar_one()
        if active_count <= 1:
            raise ValidationError("Debe existir al menos un medio de pago activo")

    pm.activo = False
    await _write_audit(
        session,
        actor,
        accion="payment_method.deactivate",
        entidad="payment_method",
        entidad_id=pm.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return pm


async def activate_payment_method(
    session: AsyncSession, actor: AuthContext, payment_method_id: uuid.UUID, ip: str | None = None
) -> PaymentMethod:
    pm = await _get_payment_method_or_404(session, actor, payment_method_id)
    pm.activo = True
    await _write_audit(
        session,
        actor,
        accion="payment_method.activate",
        entidad="payment_method",
        entidad_id=pm.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return pm


# --------------------------------------------------------------------------
# POS terminals
# --------------------------------------------------------------------------


async def _assert_location_in_company(
    session: AsyncSession, actor: AuthContext, location_id: uuid.UUID
) -> Location:
    """
    Empresa distinta -> 404. Misma empresa pero fuera de `user_locations` ->
    403 (mismo criterio que `application/locations/use_cases.py`,
    `application/orders/shared.py::get_location_in_scope`, y ya aplicado a
    `tables`/`kitchen_stations`). ADMIN sin restricción. Corrige la misma
    deuda técnica: `pos_terminals` solo validaba `company_id` hasta ahora.

    No aplica a `payment_methods` (arriba en este archivo): esa entidad no
    tiene `location_id` — es company-scoped por diseño (ver el docstring de
    `domain/payment_methods/models.py`), no location-scoped como
    `pos_terminals`. No hay nada que "arreglar" ahí sin inventar un modelo
    de datos nuevo, fuera del alcance de esta corrección.
    """
    location = await session.get(Location, location_id)
    if location is None or location.company_id != actor.company_id:
        raise NotFoundError("Local no encontrado")
    if not actor.can_access_location(location.id):
        raise ForbiddenError("No tiene acceso a este local")
    return location


async def _get_terminal_or_404(
    session: AsyncSession, actor: AuthContext, terminal_id: uuid.UUID
) -> PosTerminal:
    terminal = await session.get(PosTerminal, terminal_id)
    if terminal is None:
        raise NotFoundError("Terminal no encontrada")
    await _assert_location_in_company(session, actor, terminal.location_id)
    return terminal


async def list_pos_terminals(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[PosTerminal], int]:
    filters = [Location.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(PosTerminal.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(PosTerminal.location_id == location_id)

    count_stmt = (
        select(func.count())
        .select_from(PosTerminal)
        .join(Location, Location.id == PosTerminal.location_id)
        .where(*filters)
    )
    total = (await session.execute(count_stmt)).scalar_one()

    stmt = (
        select(PosTerminal)
        .join(Location, Location.id == PosTerminal.location_id)
        .where(*filters)
        .order_by(PosTerminal.nombre)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all()), total


async def create_pos_terminal(
    session: AsyncSession, actor: AuthContext, data: CreatePosTerminalInput, ip: str | None = None
) -> PosTerminal:
    await _assert_location_in_company(session, actor, data.location_id)
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")

    terminal = PosTerminal(
        id=uuid.uuid4(),
        location_id=data.location_id,
        nombre=data.nombre,
        proveedor=data.proveedor,
        codigo_comercio=data.codigo_comercio,
        activo=True,
    )
    session.add(terminal)
    await session.flush()

    await _write_audit(
        session,
        actor,
        accion="pos_terminal.create",
        entidad="pos_terminal",
        entidad_id=terminal.id,
        valor_anterior=None,
        valor_nuevo={"nombre": terminal.nombre},
        ip=ip,
    )
    await session.commit()
    return terminal


async def update_pos_terminal(
    session: AsyncSession,
    actor: AuthContext,
    terminal_id: uuid.UUID,
    data: UpdatePosTerminalInput,
    ip: str | None = None,
) -> PosTerminal:
    terminal = await _get_terminal_or_404(session, actor, terminal_id)
    valor_anterior = {"nombre": terminal.nombre}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        terminal.nombre = data.nombre
    if data.proveedor is not None:
        terminal.proveedor = data.proveedor
    if data.codigo_comercio is not None:
        terminal.codigo_comercio = data.codigo_comercio

    valor_nuevo = {"nombre": terminal.nombre}
    await _write_audit(
        session,
        actor,
        accion="pos_terminal.update",
        entidad="pos_terminal",
        entidad_id=terminal.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return terminal


async def deactivate_pos_terminal(
    session: AsyncSession, actor: AuthContext, terminal_id: uuid.UUID, ip: str | None = None
) -> PosTerminal:
    terminal = await _get_terminal_or_404(session, actor, terminal_id)
    terminal.activo = False
    await _write_audit(
        session,
        actor,
        accion="pos_terminal.deactivate",
        entidad="pos_terminal",
        entidad_id=terminal.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return terminal


async def activate_pos_terminal(
    session: AsyncSession, actor: AuthContext, terminal_id: uuid.UUID, ip: str | None = None
) -> PosTerminal:
    terminal = await _get_terminal_or_404(session, actor, terminal_id)
    terminal.activo = True
    await _write_audit(
        session,
        actor,
        accion="pos_terminal.activate",
        entidad="pos_terminal",
        entidad_id=terminal.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return terminal
