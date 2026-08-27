"""
Tests de RBAC del CRUD de ingredients (10_MODULE_04_SPEC.md §F,
Incremento 1). Mismo preset confirmado que units_of_measure: GERENTE y
BODEGA administran (`.manage`), CAJERO/GARZÓN/COCINA solo consultan
(`.view`), ADMIN todo.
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

INGREDIENTS_PERMISSION_CODES = ("ingredients.view", "ingredients.manage")


def test_los_2_codigos_estan_en_el_catalogo() -> None:
    for code in INGREDIENTS_PERMISSION_CODES:
        assert code in PERMISSION_CODES


def test_el_catalogo_de_inventario_tiene_9_codigos_en_total() -> None:
    """10_MODULE_04_SPEC.md §F propone 9 códigos (el encabezado de la
    sección dice "6", desactualizado frente a su propia lista — ajuste
    mecánico documentado en el informe de entrega, no bloqueante)."""
    inventory_codes = [
        c
        for c in PERMISSION_CODES
        if c.startswith("ingredients.")
        or c.startswith("units_of_measure.")
        or c.startswith("recipes.")
        or c.startswith("inventory.")
        or c.startswith("inventory_counts.")
    ]
    assert len(inventory_codes) == 9


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", INGREDIENTS_PERMISSION_CODES, ()),
        ("GERENTE", INGREDIENTS_PERMISSION_CODES, ()),
        ("BODEGA", INGREDIENTS_PERMISSION_CODES, ()),
        ("CAJERO", ("ingredients.view",), ("ingredients.manage",)),
        ("GARZON", ("ingredients.view",), ("ingredients.manage",)),
        ("COCINA", ("ingredients.view",), ("ingredients.manage",)),
    ],
)
def test_preset_de_ingredients_por_rol(
    role_code: str, expected_present: tuple[str, ...], expected_absent: tuple[str, ...]
) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    for code in expected_present:
        assert code in preset, f"{code} debería estar en el preset de {role_code}"
    for code in expected_absent:
        assert code not in preset, f"{code} NO debería estar en el preset de {role_code}"


def test_inventory_inventory_counts_solo_estan_en_el_preset_de_admin() -> None:
    """Códigos sembrados en el catálogo (ADMIN los recibe automático) pero
    sin asignación a ningún otro rol todavía — sin caso de uso real hasta
    los Incrementos 3/4, y sin preset cerrado en la spec.

    `recipes.view`/`.manage` YA NO están acá (Módulo 04 Incremento 2 cerró
    ese preset — ver `test_recipes_permissions.py`); solo quedan diferidos
    los códigos de `inventory.*`/`inventory_counts.manage`."""
    deferred_codes = ("inventory.view", "inventory.adjust", "inventory_counts.manage")
    for role_code in ("GERENTE", "CAJERO", "GARZON", "COCINA", "BODEGA"):
        preset = ROLE_PERMISSION_PRESETS[role_code]
        for code in deferred_codes:
            assert code not in preset, f"{code} no debería estar todavía en el preset de {role_code}"
    for code in deferred_codes:
        assert code in ROLE_PERMISSION_PRESETS["ADMIN"]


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
async def test_ingredients_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    await make_ingredient(db_session, company, location, unit)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/ingredients", headers=auth_header_for(actor_user))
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
async def test_ingredients_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location.id),
            "nombre": "Tomate",
            "unit_of_measure_id": str(unit.id),
        },
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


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
async def test_ingredients_manage_deactivate_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location, unit)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        f"/api/v1/ingredients/{ingredient.id}/deactivate", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_cajero_puede_ver_pero_no_crear_ingredientes(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    await make_ingredient(db_session, company, location, unit)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])
    headers = auth_header_for(cajero)

    view_response = await client.get("/api/v1/ingredients", headers=headers)
    assert view_response.status_code == 200

    create_response = await client.post(
        "/api/v1/ingredients",
        json={"location_id": str(location.id), "nombre": "Tomate", "unit_of_measure_id": str(unit.id)},
        headers=headers,
    )
    assert create_response.status_code == 403


@pytest.mark.asyncio
async def test_bodega_puede_crear_y_gestionar_ingredientes(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Caso explícito de la decisión confirmada: BODEGA administra
    ingredientes — es su primer caso de uso real en todo el sistema."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])
    headers = auth_header_for(bodega)

    create_response = await client.post(
        "/api/v1/ingredients",
        json={"location_id": str(location.id), "nombre": "Tomate", "unit_of_measure_id": str(unit.id)},
        headers=headers,
    )
    assert create_response.status_code == 201
    ingredient_id = create_response.json()["id"]

    deactivate_response = await client.post(
        f"/api/v1/ingredients/{ingredient_id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
