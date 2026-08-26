"""
Tests de aplicación del CRUD de cash_registers (08_MODULE_03_CAJA_SPEC.md
v1.3 §H, §F.1b, §L "Aplicación"), sin pasar por HTTP — mismo criterio que
`tests/application/test_cash_use_cases.py`.
"""

from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.application.auth.context import load_auth_context
from gastroerp.application.cash import use_cases
from gastroerp.application.cash.dto import (
    CreateCashRegisterInput,
    OpenCashSessionInput,
    UpdateCashRegisterInput,
)
from gastroerp.domain.errors import ForbiddenError, NotFoundError, ValidationError
from tests.conftest import make_cash_register, make_company, make_location, make_user, seed_company


async def _admin_context(session: AsyncSession, company, location):
    roles = await seed_company(session, company)
    admin, _ = await make_user(session, company, roles["ADMIN"], [location])
    return await load_auth_context(session, admin.id)


@pytest.mark.asyncio
async def test_crear_caja_caso_feliz(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    actor = await _admin_context(db_session, company, location)

    register = await use_cases.create_cash_register(
        db_session, actor, CreateCashRegisterInput(location_id=location.id, nombre="Caja Principal")
    )

    assert register.nombre == "Caja Principal"
    assert register.location_id == location.id
    assert register.company_id == company.id
    assert register.activo is True


@pytest.mark.asyncio
async def test_crear_caja_con_nombre_vacio_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.create_cash_register(
            db_session, actor, CreateCashRegisterInput(location_id=location.id, nombre="   ")
        )


@pytest.mark.asyncio
async def test_crear_caja_en_local_de_otra_empresa_da_404(db_session: AsyncSession) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    actor_b = await _admin_context(db_session, company_b, location_b)

    with pytest.raises(NotFoundError):
        await use_cases.create_cash_register(
            db_session, actor_b, CreateCashRegisterInput(location_id=location_a.id, nombre="Caja Ajena")
        )


@pytest.mark.asyncio
async def test_gerente_sin_acceso_al_local_no_puede_crear_caja(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])
    actor = await load_auth_context(db_session, gerente.id)

    with pytest.raises(ForbiddenError):
        await use_cases.create_cash_register(
            db_session, actor, CreateCashRegisterInput(location_id=location_ajeno.id, nombre="Caja Ajena")
        )


@pytest.mark.asyncio
async def test_editar_caja_cambia_nombre(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location, nombre="Vieja")
    actor = await _admin_context(db_session, company, location)

    updated = await use_cases.update_cash_register(
        db_session, actor, register.id, UpdateCashRegisterInput(nombre="Nueva")
    )
    assert updated.nombre == "Nueva"


@pytest.mark.asyncio
async def test_editar_caja_con_nombre_vacio_es_rechazado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    with pytest.raises(ValidationError):
        await use_cases.update_cash_register(
            db_session, actor, register.id, UpdateCashRegisterInput(nombre="  ")
        )


@pytest.mark.asyncio
async def test_desactivar_y_reactivar_caja(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    deactivated = await use_cases.deactivate_cash_register(db_session, actor, register.id)
    assert deactivated.activo is False

    reactivated = await use_cases.activate_cash_register(db_session, actor, register.id)
    assert reactivated.activo is True


@pytest.mark.asyncio
async def test_desactivar_caja_con_turno_abierto_es_rechazado(db_session: AsyncSession) -> None:
    """§F.1b (v1.3, gap real encontrado al cerrar el CRUD de
    cash_registers): mismo patrón que kitchen_stations ("no desactivar una
    estación con productos activos sin reubicarlos primero")."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    actor = await _admin_context(db_session, company, location)

    await use_cases.open_cash_session(
        db_session, actor, OpenCashSessionInput(cash_register_id=register.id, fondo_inicial=Decimal("0"))
    )

    with pytest.raises(ValidationError):
        await use_cases.deactivate_cash_register(db_session, actor, register.id)


@pytest.mark.asyncio
async def test_desactivar_caja_es_valido_una_vez_cerrado_el_turno(db_session: AsyncSession) -> None:
    from gastroerp.application.cash.dto import CloseCashSessionInput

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

    deactivated = await use_cases.deactivate_cash_register(db_session, actor, register.id)
    assert deactivated.activo is False


@pytest.mark.asyncio
async def test_list_cash_registers_filtra_por_local_autorizado(db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    await make_cash_register(db_session, company, location_autorizado, nombre="Caja Autorizada")
    await make_cash_register(db_session, company, location_ajeno, nombre="Caja Ajena")

    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])
    actor = await load_auth_context(db_session, gerente.id)

    registers, total = await use_cases.list_cash_registers(db_session, actor, limit=50, offset=0)
    assert total == 1
    assert registers[0].nombre == "Caja Autorizada"
