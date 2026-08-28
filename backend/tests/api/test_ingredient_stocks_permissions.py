"""
Tests de RBAC de `GET /api/v1/ingredients/{id}/stocks` (10_MODULE_04_SPEC.md
v1.5 §F, §K.4, Incremento 4) — primer caso de uso real de `inventory.view`.
GERENTE/BODEGA lo reciben ("todos los .manage/.view de este módulo", §F,
CERRADO); CAJERO/GARZÓN/COCINA NO — §F solo los nombra para
`ingredients`/`units_of_measure`/`recipes`, sin mencionar `inventory`
(ambigüedad resuelta con el default más restrictivo, ver informe de
entrega del Incremento 4).
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_location,
    make_unit_of_measure,
    make_user,
    seed_company,
)


def test_inventory_view_esta_en_el_catalogo() -> None:
    assert "inventory.view" in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present",
    [
        ("ADMIN", True),
        ("GERENTE", True),
        ("BODEGA", True),
        ("CAJERO", False),
        ("GARZON", False),
        ("COCINA", False),
    ],
)
def test_preset_de_inventory_view_por_rol(role_code: str, expected_present: bool) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    if expected_present:
        assert "inventory.view" in preset, f"inventory.view debería estar en el preset de {role_code}"
    else:
        assert (
            "inventory.view" not in preset
        ), f"inventory.view NO debería estar en el preset de {role_code}"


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
        ("BODEGA", 200),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_ingredient_stocks_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get(
        f"/api/v1/ingredients/{ingredient.id}/stocks", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status
