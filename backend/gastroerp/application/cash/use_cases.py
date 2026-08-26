"""
Casos de uso de Caja — 08_MODULE_03_CAJA_SPEC.md §D, §E, §F.
`cash_registers` + `cash_sessions` + `cash_movements` (apertura y cierre de
turno con concurrencia protegida, movimientos manuales). `close_cash_session`
incluye los pagos en efectivo del turno en `efectivo_esperado` desde que
`payments` existe (§D, §F.7) — ver `application/cash/payments.py` para el
registro de pagos en sí, que vive en un archivo separado (mismo patrón que
`application/products/variants.py` junto a `use_cases.py`).

Concurrencia (§D: "no puede haber dos cash_sessions en estado=abierta para
la misma cash_register_id simultáneamente"): a diferencia de la apertura de
mesa en Módulo 02 (`UPDATE tables ... WHERE estado = 'libre'`, un flip
atómico de una columna en la fila existente), `cash_registers` no tiene
ningún campo "estado"/"turno abierto" propio (§D no lo documenta) — la
condición real es sobre las FILAS HIJAS de `cash_sessions`, no sobre la fila
padre, así que no hay una columna que flipear condicionalmente. En su lugar,
`open_cash_session` toma `SELECT ... FOR UPDATE` sobre la fila de la caja
ANTES de verificar si ya existe un turno abierto e insertar el nuevo —
mismo principio que ya usa `application/orders/use_cases.py::add_item`
(bloquear la fila "contenedora" para serializar el chequeo + la escritura
como una unidad atómica), aplicado a una fila padre en vez de a un flag
propio.
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import AuthContext
from gastroerp.application.cash.dto import (
    CloseCashSessionInput,
    CreateCashMovementInput,
    CreateCashRegisterInput,
    OpenCashSessionInput,
    UpdateCashRegisterInput,
)
from gastroerp.application.cash.shared import (
    get_cash_register_in_scope,
    get_cash_session_or_404,
    get_location_in_scope,
    write_cash_audit,
)
from gastroerp.domain.cash.calculations import (
    MOVEMENT_TYPES,
    calculate_diferencia,
    calculate_efectivo_esperado,
)
from gastroerp.domain.cash.models import CashMovement, CashRegister, CashSession, Payment
from gastroerp.domain.payment_methods.models import PaymentMethod
from gastroerp.domain.errors import ConflictError, ValidationError


async def open_cash_session(
    session: AsyncSession, actor: AuthContext, data: OpenCashSessionInput, ip: str | None = None
) -> CashSession:
    register = await get_cash_register_in_scope(session, actor, data.cash_register_id)
    if not register.activo:
        raise ValidationError("La caja está desactivada")

    if data.fondo_inicial < 0:
        raise ValidationError("El fondo inicial no puede ser negativo")

    # Bloquea la fila de la caja ANTES de verificar/insertar — ver docstring
    # del módulo. Dos aperturas concurrentes sobre la MISMA caja quedan
    # serializadas por este lock; la segunda ve el turno recién insertado
    # por la primera y falla con 409.
    locked_register = (
        await session.execute(
            select(CashRegister).where(CashRegister.id == register.id).with_for_update()
        )
    ).scalar_one()

    existing_open = (
        await session.execute(
            select(CashSession.id).where(
                CashSession.cash_register_id == locked_register.id,
                CashSession.estado == "abierta",
            )
        )
    ).scalar_one_or_none()
    if existing_open is not None:
        raise ConflictError("Ya hay un turno abierto en esta caja")

    cash_session = CashSession(
        id=uuid.uuid4(),
        cash_register_id=locked_register.id,
        usuario_apertura_id=actor.user_id,
        fondo_inicial=data.fondo_inicial,
        estado="abierta",
    )
    session.add(cash_session)
    await session.flush()

    await write_cash_audit(
        session,
        actor,
        accion="cash_session.open",
        modulo="caja.cash_sessions",
        entidad="cash_session",
        entidad_id=cash_session.id,
        valor_anterior=None,
        valor_nuevo={
            "cash_register_id": str(locked_register.id),
            "fondo_inicial": str(data.fondo_inicial),
        },
        ip=ip,
    )
    await session.commit()
    await session.refresh(cash_session)
    return cash_session


async def _sum_movements(
    session: AsyncSession, cash_session_id: uuid.UUID, tipos: tuple[str, ...]
) -> Decimal:
    stmt = select(func.coalesce(func.sum(CashMovement.monto), 0)).where(
        CashMovement.cash_session_id == cash_session_id, CashMovement.tipo.in_(tipos)
    )
    return (await session.execute(stmt)).scalar_one()


async def _sum_cash_payments(session: AsyncSession, cash_session_id: uuid.UUID) -> Decimal:
    """Pagos en efectivo (no anulados) registrados en este turno (§D, §F.7)
    — un `payments.anulado = true` no cuenta, mismo criterio que
    `application/cash/payments.py::_saldo_pendiente`."""
    stmt = (
        select(func.coalesce(func.sum(Payment.monto), 0))
        .select_from(Payment)
        .join(PaymentMethod, PaymentMethod.id == Payment.payment_method_id)
        .where(
            Payment.cash_session_id == cash_session_id,
            Payment.anulado.is_(False),
            PaymentMethod.tipo == "efectivo",
        )
    )
    return (await session.execute(stmt)).scalar_one()


async def close_cash_session(
    session: AsyncSession,
    actor: AuthContext,
    cash_session_id: uuid.UUID,
    data: CloseCashSessionInput,
    ip: str | None = None,
) -> CashSession:
    cash_session = await get_cash_session_or_404(session, actor, cash_session_id)

    if data.efectivo_contado < 0:
        raise ValidationError("El efectivo contado no puede ser negativo")

    pagos_efectivo = await _sum_cash_payments(session, cash_session.id)
    ingresos = await _sum_movements(session, cash_session.id, ("ingreso",))
    egresos_y_retiros = await _sum_movements(session, cash_session.id, ("egreso", "retiro"))
    efectivo_esperado = calculate_efectivo_esperado(
        fondo_inicial=cash_session.fondo_inicial,
        pagos_efectivo=pagos_efectivo,
        ingresos=ingresos,
        egresos_y_retiros=egresos_y_retiros,
    )
    diferencia = calculate_diferencia(
        efectivo_contado=data.efectivo_contado, efectivo_esperado=efectivo_esperado
    )

    stmt = (
        update(CashSession)
        .where(CashSession.id == cash_session.id, CashSession.estado == "abierta")
        .values(
            estado="cerrada",
            cerrada_en=func.now(),
            usuario_cierre_id=actor.user_id,
            efectivo_esperado=efectivo_esperado,
            efectivo_contado=data.efectivo_contado,
            diferencia=diferencia,
        )
    )
    result = await session.execute(stmt)
    if result.rowcount != 1:
        raise ConflictError("El turno ya está cerrado")

    await session.refresh(cash_session)

    await write_cash_audit(
        session,
        actor,
        accion="cash_session.close",
        modulo="caja.cash_sessions",
        entidad="cash_session",
        entidad_id=cash_session.id,
        valor_anterior=None,
        valor_nuevo={
            "efectivo_esperado": str(efectivo_esperado),
            "efectivo_contado": str(data.efectivo_contado),
            "diferencia": str(diferencia),
        },
        ip=ip,
    )
    await session.commit()
    return cash_session


async def create_cash_movement(
    session: AsyncSession,
    actor: AuthContext,
    cash_session_id: uuid.UUID,
    data: CreateCashMovementInput,
    ip: str | None = None,
) -> CashMovement:
    cash_session = await get_cash_session_or_404(session, actor, cash_session_id)

    if data.tipo not in MOVEMENT_TYPES:
        raise ValidationError(f"Tipo de movimiento inválido. Valores permitidos: {sorted(MOVEMENT_TYPES)}")
    if data.monto <= 0:
        raise ValidationError("El monto debe ser mayor a 0")
    if not data.motivo.strip():
        raise ValidationError("El motivo es obligatorio")
    if cash_session.estado != "abierta":
        raise ValidationError("No se pueden registrar movimientos en un turno cerrado")

    movement = CashMovement(
        id=uuid.uuid4(),
        cash_session_id=cash_session.id,
        tipo=data.tipo,
        monto=data.monto,
        motivo=data.motivo,
        usuario_id=actor.user_id,
    )
    session.add(movement)
    await session.commit()
    await session.refresh(movement)
    return movement


async def get_cash_session(
    session: AsyncSession, actor: AuthContext, cash_session_id: uuid.UUID
) -> CashSession:
    return await get_cash_session_or_404(session, actor, cash_session_id)


async def list_payments_for_cash_session(
    session: AsyncSession,
    actor: AuthContext,
    cash_session_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Payment], int]:
    """§H (gap real cerrado antes del frontend de Caja): lista plana de los
    pagos del turno — el desglose por medio de pago/propinas se agrega en el
    cliente (mismo criterio ya usado en el POS de Módulo 02), no se inventa
    un DTO de resumen server-side nuevo."""
    await get_cash_session_or_404(session, actor, cash_session_id)

    filters = [Payment.cash_session_id == cash_session_id]
    total = (
        await session.execute(select(func.count()).select_from(Payment).where(*filters))
    ).scalar_one()
    stmt = (
        select(Payment)
        .where(*filters)
        .order_by(Payment.created_at)
        .limit(limit)
        .offset(offset)
    )
    payments = list((await session.execute(stmt)).scalars().all())
    return payments, total


async def list_movements_for_cash_session(
    session: AsyncSession,
    actor: AuthContext,
    cash_session_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[CashMovement], int]:
    """§H: lista plana de los movimientos manuales del turno (ingreso/egreso/
    retiro) — no existía ningún GET para esto antes de este incremento."""
    await get_cash_session_or_404(session, actor, cash_session_id)

    filters = [CashMovement.cash_session_id == cash_session_id]
    total = (
        await session.execute(select(func.count()).select_from(CashMovement).where(*filters))
    ).scalar_one()
    stmt = (
        select(CashMovement)
        .where(*filters)
        .order_by(CashMovement.created_at)
        .limit(limit)
        .offset(offset)
    )
    movements = list((await session.execute(stmt)).scalars().all())
    return movements, total


async def list_cash_sessions(
    session: AsyncSession,
    actor: AuthContext,
    *,
    cash_register_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    estado: str | None = None,
    limit: int,
    offset: int,
) -> tuple[list[CashSession], int]:
    filters = [CashRegister.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(CashRegister.location_id.in_(actor.location_ids))
    if cash_register_id is not None:
        filters.append(CashSession.cash_register_id == cash_register_id)
    if location_id is not None:
        filters.append(CashRegister.location_id == location_id)
    if estado is not None:
        filters.append(CashSession.estado == estado)

    joined = select(CashSession).join(CashRegister, CashRegister.id == CashSession.cash_register_id)

    total = (
        await session.execute(
            select(func.count())
            .select_from(CashSession)
            .join(CashRegister, CashRegister.id == CashSession.cash_register_id)
            .where(*filters)
        )
    ).scalar_one()
    stmt = joined.where(*filters).order_by(CashSession.abierta_en.desc()).limit(limit).offset(offset)
    sessions = list((await session.execute(stmt)).scalars().all())
    return sessions, total


# --------------------------------------------------------------------------
# CRUD de cash_registers (§H, gap real encontrado al cerrar el Incremento 1:
# sin esto no existía ninguna vía de crear una caja real, y
# `POST /cash-sessions` quedaba inutilizable en producción). Mismo patrón
# CRUD estándar de `application/tables/use_cases.py` (location-scoped,
# activar/desactivar como acciones separadas).
# --------------------------------------------------------------------------


async def list_cash_registers(
    session: AsyncSession,
    actor: AuthContext,
    location_id: uuid.UUID | None = None,
    *,
    limit: int,
    offset: int,
) -> tuple[list[CashRegister], int]:
    filters = [CashRegister.company_id == actor.company_id]
    if not actor.is_admin:
        filters.append(CashRegister.location_id.in_(actor.location_ids))
    if location_id is not None:
        filters.append(CashRegister.location_id == location_id)

    total = (
        await session.execute(select(func.count()).select_from(CashRegister).where(*filters))
    ).scalar_one()
    stmt = (
        select(CashRegister).where(*filters).order_by(CashRegister.nombre).limit(limit).offset(offset)
    )
    registers = list((await session.execute(stmt)).scalars().all())
    return registers, total


async def create_cash_register(
    session: AsyncSession, actor: AuthContext, data: CreateCashRegisterInput, ip: str | None = None
) -> CashRegister:
    location = await get_location_in_scope(session, actor, data.location_id)
    if not data.nombre.strip():
        raise ValidationError("El nombre es obligatorio")

    register = CashRegister(
        id=uuid.uuid4(),
        company_id=location.company_id,
        location_id=location.id,
        nombre=data.nombre,
        activo=True,
    )
    session.add(register)
    await session.flush()

    await write_cash_audit(
        session,
        actor,
        accion="cash_register.create",
        modulo="caja.cash_registers",
        entidad="cash_register",
        entidad_id=register.id,
        valor_anterior=None,
        valor_nuevo={"nombre": register.nombre, "location_id": str(location.id)},
        ip=ip,
    )
    await session.commit()
    return register


async def update_cash_register(
    session: AsyncSession,
    actor: AuthContext,
    register_id: uuid.UUID,
    data: UpdateCashRegisterInput,
    ip: str | None = None,
) -> CashRegister:
    register = await get_cash_register_in_scope(session, actor, register_id)
    valor_anterior = {"nombre": register.nombre}

    if data.nombre is not None:
        if not data.nombre.strip():
            raise ValidationError("El nombre es obligatorio")
        register.nombre = data.nombre

    valor_nuevo = {"nombre": register.nombre}
    await write_cash_audit(
        session,
        actor,
        accion="cash_register.update",
        modulo="caja.cash_registers",
        entidad="cash_register",
        entidad_id=register.id,
        valor_anterior=valor_anterior,
        valor_nuevo=valor_nuevo,
        ip=ip,
    )
    await session.commit()
    return register


async def deactivate_cash_register(
    session: AsyncSession, actor: AuthContext, register_id: uuid.UUID, ip: str | None = None
) -> CashRegister:
    """§F.1b (gap real encontrado al cerrar el CRUD de cash_registers): no
    se puede desactivar una caja con un turno abierto — mismo patrón que
    `application/kitchen_stations/use_cases.py::update_kitchen_station`
    ("no desactivar una estación con productos activos asignados")."""
    register = await get_cash_register_in_scope(session, actor, register_id)

    open_session_stmt = select(CashSession.id).where(
        CashSession.cash_register_id == register.id, CashSession.estado == "abierta"
    )
    has_open_session = (await session.execute(open_session_stmt)).scalar_one_or_none() is not None
    if has_open_session:
        raise ValidationError(
            "Esta caja tiene un turno abierto, ciérrelo antes de desactivarla"
        )

    register.activo = False
    await write_cash_audit(
        session,
        actor,
        accion="cash_register.deactivate",
        modulo="caja.cash_registers",
        entidad="cash_register",
        entidad_id=register.id,
        valor_anterior={"activo": True},
        valor_nuevo={"activo": False},
        ip=ip,
    )
    await session.commit()
    return register


async def activate_cash_register(
    session: AsyncSession, actor: AuthContext, register_id: uuid.UUID, ip: str | None = None
) -> CashRegister:
    register = await get_cash_register_in_scope(session, actor, register_id)
    register.activo = True
    await write_cash_audit(
        session,
        actor,
        accion="cash_register.activate",
        modulo="caja.cash_registers",
        entidad="cash_register",
        entidad_id=register.id,
        valor_anterior={"activo": False},
        valor_nuevo={"activo": True},
        ip=ip,
    )
    await session.commit()
    return register
