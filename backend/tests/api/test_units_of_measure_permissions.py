"""
Tests de RBAC del CRUD de units_of_measure (10_MODULE_04_SPEC.md §F,
Incremento 1). Decisión de preset confirmada explícitamente por el Product
Owner (no estaba cerrada en la spec): GERENTE y BODEGA administran
(`.manage`), CAJERO/GARZÓN/COCINA solo consultan (`.view`), ADMIN todo.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import (
    auth_header_for,
    make_company,
    make_location,
    make_unit_of_measure,
    make_user,
    seed_company,
)

UNITS_OF_MEASURE_PERMISSION_CODES = ("units_of_measure.view", "units_of_measure.manage")


def test_los_2_codigos_estan_en_el_catalogo() -> None:
    for code in UNITS_OF_MEASURE_PERMISSION_CODES:
        assert code in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", UNITS_OF_MEASURE_PERMISSION_CODES, ()),
        ("GERENTE", UNITS_OF_MEASURE_PERMISSION_CODES, ()),
        ("BODEGA", UNITS_OF_MEASURE_PERMISSION_CODES, ()),
        ("CAJERO", ("units_of_measure.view",), ("units_of_measure.manage",)),
        ("GARZON", ("units_of_measure.view",), ("units_of_measure.manage",)),
        ("COCINA", ("units_of_measure.view",), ("units_of_measure.manage",)),
    ],
)
def test_preset_de_units_of_measure_por_rol(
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
    [
        ("ADMIN", 200),
        ("GERENTE", 200),
        ("CAJERO", 200),
        ("GARZON", 200),
        ("COCINA", 200),
        ("BODEGA", 200),
    ],
)
async def test_units_of_measure_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_unit_of_measure(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/units-of-measure", headers=auth_header_for(actor_user))
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 201),
        ("GERENTE", 201),
        ("BODEGA", 201),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_units_of_measure_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/units-of-measure",
        json={"nombre": "un"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_cajero_puede_ver_pero_no_crear_unidades(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_unit_of_measure(db_session, company)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])
    headers = auth_header_for(cajero)

    view_response = await client.get("/api/v1/units-of-measure", headers=headers)
    assert view_response.status_code == 200

    create_response = await client.post(
        "/api/v1/units-of-measure", json={"nombre": "un"}, headers=headers
    )
    assert create_response.status_code == 403


@pytest.mark.asyncio
async def test_bodega_puede_crear_unidades(client: AsyncClient, db_session: AsyncSession) -> None:
    """Caso explícito de la decisión confirmada: BODEGA es el primer rol
    operativo con `.manage` real en el sistema."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])

    response = await client.post(
        "/api/v1/units-of-measure", json={"nombre": "un"}, headers=auth_header_for(bodega)
    )
    assert response.status_code == 201
