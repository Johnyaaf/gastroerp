"""
Tests de RBAC de los 3 códigos de permisos de Reportes (14_MODULE_06_SPEC.md
v1.0 §G, Incremento 1). Sin endpoint `/reports` todavía (Incrementos 2/3) —
se verifica el catálogo, el preset por rol, y que el seed real (Postgres)
efectivamente otorga/no otorga cada código via `GET /roles/{id}/permissions`.
Preset ya cerrado en la spec: ADMIN y GERENTE los 3, BODEGA solo
`reports.view.inventory`, CAJERO/GARZÓN/COCINA ninguno.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company

REPORTS_PERMISSION_CODES = (
    "reports.view.sales",
    "reports.view.profitability",
    "reports.view.inventory",
)


def test_los_3_codigos_estan_en_el_catalogo() -> None:
    for code in REPORTS_PERMISSION_CODES:
        assert code in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", REPORTS_PERMISSION_CODES, ()),
        ("GERENTE", REPORTS_PERMISSION_CODES, ()),
        ("BODEGA", ("reports.view.inventory",), ("reports.view.sales", "reports.view.profitability")),
        ("CAJERO", (), REPORTS_PERMISSION_CODES),
        ("GARZON", (), REPORTS_PERMISSION_CODES),
        ("COCINA", (), REPORTS_PERMISSION_CODES),
    ],
)
def test_preset_de_reportes_por_rol(
    role_code: str, expected_present: tuple[str, ...], expected_absent: tuple[str, ...]
) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    for code in expected_present:
        assert code in preset, f"{code} debería estar en el preset de {role_code}"
    for code in expected_absent:
        assert code not in preset, f"{code} NO debería estar en el preset de {role_code}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", REPORTS_PERMISSION_CODES, ()),
        ("GERENTE", REPORTS_PERMISSION_CODES, ()),
        ("BODEGA", ("reports.view.inventory",), ("reports.view.sales", "reports.view.profitability")),
        ("CAJERO", (), REPORTS_PERMISSION_CODES),
        ("GARZON", (), REPORTS_PERMISSION_CODES),
        ("COCINA", (), REPORTS_PERMISSION_CODES),
    ],
)
async def test_seed_real_otorga_los_permisos_de_reportes_correctos_por_rol(
    client: AsyncClient,
    db_session: AsyncSession,
    role_code: str,
    expected_present: tuple[str, ...],
    expected_absent: tuple[str, ...],
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.get(
        f"/api/v1/roles/{roles[role_code].id}/permissions", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    granted = response.json()["permissions"]

    for code in expected_present:
        assert code in granted, f"{code} debería estar seedeado para {role_code}"
    for code in expected_absent:
        assert code not in granted, f"{code} NO debería estar seedeado para {role_code}"
