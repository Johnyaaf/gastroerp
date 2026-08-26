"""
Tests de RBAC del CRUD de cash_registers (08_MODULE_03_CAJA_SPEC.md v1.2
§G, §L "Permisos"): un positivo/negativo por código, más la verificación de
que el preset por rol coincide exactamente con la tabla de §G.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import auth_header_for, make_cash_register, make_company, make_location, make_user, seed_company

CASH_REGISTERS_PERMISSION_CODES = ("cash_registers.view", "cash_registers.manage")


def test_los_2_codigos_estan_en_el_catalogo() -> None:
    for code in CASH_REGISTERS_PERMISSION_CODES:
        assert code in PERMISSION_CODES


def test_el_catalogo_tiene_10_codigos_de_caja_en_total() -> None:
    caja_codes = [
        c
        for c in PERMISSION_CODES
        if c.startswith("cash_") or c.startswith("payments.") or c == "orders.close"
    ]
    assert len(caja_codes) == 10


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", CASH_REGISTERS_PERMISSION_CODES, ()),
        ("GERENTE", CASH_REGISTERS_PERMISSION_CODES, ()),
        ("CAJERO", ("cash_registers.view",), ("cash_registers.manage",)),
        ("GARZON", (), CASH_REGISTERS_PERMISSION_CODES),
        ("COCINA", (), CASH_REGISTERS_PERMISSION_CODES),
        ("BODEGA", (), CASH_REGISTERS_PERMISSION_CODES),
    ],
)
def test_preset_de_cash_registers_por_rol_coincide_con_g(
    role_code: str, expected_present: tuple[str, ...], expected_absent: tuple[str, ...]
) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    for code in expected_present:
        assert code in preset, f"{code} debería estar en el preset de {role_code}"
    for code in expected_absent:
        assert code not in preset, f"{code} NO debería estar en el preset de {role_code}"


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 200), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_registers_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/cash-registers", headers=auth_header_for(actor_user))
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 201), ("GERENTE", 201), ("CAJERO", 403), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_registers_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location.id), "nombre": "Caja de prueba"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 403), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_registers_manage_deactivate_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        f"/api/v1/cash-registers/{register.id}/deactivate", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_cajero_puede_ver_pero_no_crear_cajas(client: AsyncClient, db_session: AsyncSession) -> None:
    """Caso explícito de §G: CAJERO tiene `cash_registers.view` pero no
    `cash_registers.manage` — puede listar, no puede crear."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_cash_register(db_session, company, location)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])
    headers = auth_header_for(cajero)

    view_response = await client.get("/api/v1/cash-registers", headers=headers)
    assert view_response.status_code == 200

    create_response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location.id), "nombre": "Caja Cajero"},
        headers=headers,
    )
    assert create_response.status_code == 403
