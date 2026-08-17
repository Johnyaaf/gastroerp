"""
Tests de aplicación de Caja (08_MODULE_03_CAJA_SPEC.md §L "Aplicación"): caso
feliz + violaciones de cada regla de §F, contra PostgreSQL real. Llaman
directamente a `application/cash/use_cases.py`, sin pasar por HTTP — mismo
criterio que `tests/application/test_orders_use_cases.py`.
"""

from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.cash import use_cases
from gastroerp.application.cash.dto import (
    CloseCashSessionInput,
    CreateCashMovementInput,
    OpenCashSessionInput,
)
from gastroerp.domain.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from tests.conftest import (
    make_cash_register,
    make_company,
    make_location,
    make_user,
    seed_company,
)


async def _admin_context(session: AsyncSession, company, location):
    roles = await seed_company(session, company)
    admin, _ = await make_user(session, company, roles["ADMIN"], [location])
    return await load_auth_context(session, admin.id)


@pytest.mark.asyncio
async def test_abrir_turno_caso_feliz(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session,
        actor,
        OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("50000")),
    )

    assert cash_session.estado == "abierta"
    assert cash_session.cash_register_id == register.id
    assert cash_session.fondo_inicial == Decimal("50000")
    assert cash_session.usuario_apertura_id == actor.user_id
    assert cash_session.cerrada_en is None


@pytest.mark.asyncio
async def test_abrir_turno_con_otro_ya_abierto_en_la_misma_caja_da_conflicto(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ConflictError):
        await use_cases.open_cash_session(
            db_session,
            actor,
            OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0")),
        )


@pytest.mark.asyncio
async def test_abrir_turno_en_caja_ya_cerrada_previamente_es_valido(db_session: AsyncSession) -> None:
    """No hay límite de UN turno por caja en el tiempo — solo no puede haber
    DOS turnos abiertos simultáneamente (§D)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    first = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )
    await use_cases.close_cash_session(
        db_session, actor, first.id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
    )

    second = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )
    assert second.estado == "abierta"
    assert second.id != first.id


@pytest.mark.asyncio
async def test_abrir_turno_con_fondo_inicial_negativo_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.open_cash_session(
            db_session,
            actor,
            OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("-100")),
        )


@pytest.mark.asyncio
async def test_abrir_turno_en_caja_desactivada_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location, activo=False)
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.open_cash_session(
            db_session,
            actor,
            OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0")),
        )


@pytest.mark.asyncio
async def test_abrir_turno_en_caja_de_otra_empresa_da_404(db_session: AsyncSession) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    register_a = await make_cash_register(db_session, company_a, location_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    actor_b = await _admin_context(db_session, company_b, location_b)

    with pytest.raises(NotFoundError):
        await use_cases.open_cash_session(
            db_session,
            actor_b,
            OpenCashSessionInput(cash_register_id=register_a.id, fondo_inicial=Decimal("0")),
        )


@pytest.mark.asyncio
async def test_gerente_sin_acceso_al_local_no_puede_abrir_turno(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    register = await make_cash_register(db_session, company, location_ajeno)

    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])
    actor = await load_auth_context(db_session, gerente.id)

    with pytest.raises(ForbiddenError):
        await use_cases.open_cash_session(
            db_session,
            actor,
            OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0")),
        )


@pytest.mark.asyncio
async def test_cerrar_turno_calcula_efectivo_esperado_y_diferencia_con_movimientos(
    db_session: AsyncSession,
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session,
        actor,
        OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("50000")),
    )
    await use_cases.create_cash_movement(
        db_session,
        actor,
        cash_session.id,
        CreateCashMovementInput(tipo="ingreso", monto=Decimal("10000"), motivo="Vuelto adicional"),
    )
    await use_cases.create_cash_movement(
        db_session,
        actor,
        cash_session.id,
        CreateCashMovementInput(tipo="egreso", monto=Decimal("5000"), motivo="Compra de insumos"),
    )
    await use_cases.create_cash_movement(
        db_session,
        actor,
        cash_session.id,
        CreateCashMovementInput(tipo="retiro", monto=Decimal("3000"), motivo="Retiro a bóveda"),
    )

    # 50000 + 10000 - 5000 - 3000 = 52000
    closed = await use_cases.close_cash_session(
        db_session, actor, cash_session.id, CloseCashSessionInput(efectivo_contado=Decimal("52500"))
    )

    assert closed.estado == "cerrada"
    assert closed.efectivo_esperado == Decimal("52000")
    assert closed.efectivo_contado == Decimal("52500")
    assert closed.diferencia == Decimal("500")
    assert closed.usuario_cierre_id == actor.user_id
    assert closed.cerrada_en is not None


@pytest.mark.asyncio
async def test_cerrar_turno_ya_cerrado_da_conflicto(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )
    await use_cases.close_cash_session(
        db_session, actor, cash_session.id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
    )

    with pytest.raises(ConflictError):
        await use_cases.close_cash_session(
            db_session, actor, cash_session.id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
        )


@pytest.mark.asyncio
async def test_cerrar_turno_con_efectivo_contado_negativo_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await use_cases.close_cash_session(
            db_session, actor, cash_session.id, CloseCashSessionInput(efectivo_contado=Decimal("-1"))
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("tipo", ["ingreso", "egreso", "retiro"])
async def test_registrar_movimiento_manual_caso_feliz(db_session: AsyncSession, tipo: str) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    movement = await use_cases.create_cash_movement(
        db_session,
        actor,
        cash_session.id,
        CreateCashMovementInput(tipo=tipo, monto=Decimal("1000"), motivo="Motivo de prueba"),
    )

    assert movement.tipo == tipo
    assert movement.monto == Decimal("1000")
    assert movement.usuario_id == actor.user_id
    assert movement.cash_session_id == cash_session.id


@pytest.mark.asyncio
async def test_registrar_movimiento_con_tipo_invalido_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await use_cases.create_cash_movement(
            db_session,
            actor,
            cash_session.id,
            CreateCashMovementInput(tipo="deposito", monto=Decimal("1000"), motivo="Motivo"),
        )


@pytest.mark.asyncio
async def test_registrar_movimiento_con_monto_no_positivo_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await use_cases.create_cash_movement(
            db_session,
            actor,
            cash_session.id,
            CreateCashMovementInput(tipo="ingreso", monto=Decimal("0"), motivo="Motivo"),
        )


@pytest.mark.asyncio
async def test_registrar_movimiento_con_motivo_vacio_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await use_cases.create_cash_movement(
            db_session,
            actor,
            cash_session.id,
            CreateCashMovementInput(tipo="ingreso", monto=Decimal("1000"), motivo="   "),
        )


@pytest.mark.asyncio
async def test_registrar_movimiento_en_turno_cerrado_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    cash_session = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )
    await use_cases.close_cash_session(
        db_session, actor, cash_session.id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await use_cases.create_cash_movement(
            db_session,
            actor,
            cash_session.id,
            CreateCashMovementInput(tipo="ingreso", monto=Decimal("1000"), motivo="Motivo"),
        )


@pytest.mark.asyncio
async def test_list_cash_sessions_filtra_por_caja_y_estado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register_1 = await make_cash_register(db_session, company, location, nombre="Caja 1")
    register_2 = await make_cash_register(db_session, company, location, nombre="Caja 2")
    actor = await _admin_context(db_session, company, location)

    session_1 = await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register_1.id, fondo_inicial=Decimal("0"))
    )
    await use_cases.close_cash_session(
        db_session, actor, session_1.id, CloseCashSessionInput(efectivo_contado=Decimal("0"))
    )
    await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register_2.id, fondo_inicial=Decimal("0"))
    )

    all_sessions, total = await use_cases.list_cash_sessions(db_session, actor, limit=50, offset=0)
    assert total == 2
    assert len(all_sessions) == 2

    only_register_1, total_1 = await use_cases.list_cash_sessions(
        db_session, actor, cash_register_id=register_1.id, limit=50, offset=0
    )
    assert total_1 == 1
    assert only_register_1[0].cash_register_id == register_1.id

    only_open, total_open = await use_cases.list_cash_sessions(
        db_session, actor, estado="abierta", limit=50, offset=0
    )
    assert total_open == 1
    assert only_open[0].cash_register_id == register_2.id
