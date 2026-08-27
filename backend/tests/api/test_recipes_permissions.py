"""
Tests de RBAC del CRUD de recipes (10_MODULE_04_SPEC.md v1.2 §F,
Incremento 2). Preset ya confirmado: GERENTE y BODEGA administran
(`.manage`), CAJERO/GARZÓN/COCINA solo consultan (`.view`), ADMIN todo —
mismo nivel que `ingredients.*`/`units_of_measure.*` del Incremento 1.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import (
    auth_header_for,
    make_category,
    make_company,
    make_ingredient,
    make_location,
    make_product,
    make_unit_of_measure,
    make_user,
    seed_company,
)

RECIPES_PERMISSION_CODES = ("recipes.view", "recipes.manage")


def test_los_2_codigos_estan_en_el_catalogo() -> None:
    for code in RECIPES_PERMISSION_CODES:
        assert code in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", RECIPES_PERMISSION_CODES, ()),
        ("GERENTE", RECIPES_PERMISSION_CODES, ()),
        ("BODEGA", RECIPES_PERMISSION_CODES, ()),
        ("CAJERO", ("recipes.view",), ("recipes.manage",)),
        ("GARZON", ("recipes.view",), ("recipes.manage",)),
        ("COCINA", ("recipes.view",), ("recipes.manage",)),
    ],
)
def test_preset_de_recipes_por_rol(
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


async def _setup(db_session):
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location, unit)
    admin, roles = await _admin(db_session, company, location)
    return company, location, product, unit, ingredient, admin, roles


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
async def test_recipes_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company, location, product, unit, ingredient, admin, roles = await _setup(db_session)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/recipes", headers=auth_header_for(actor_user))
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
async def test_recipes_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company, location, product, unit, ingredient, admin, roles = await _setup(db_session)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad": "1",
                    "unit_of_measure_id": str(unit.id),
                }
            ],
        },
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_cajero_puede_ver_pero_no_crear_recetas(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, product, unit, ingredient, admin, roles = await _setup(db_session)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])
    headers = auth_header_for(cajero)

    view_response = await client.get("/api/v1/recipes", headers=headers)
    assert view_response.status_code == 200

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad": "1",
                    "unit_of_measure_id": str(unit.id),
                }
            ],
        },
        headers=headers,
    )
    assert create_response.status_code == 403


@pytest.mark.asyncio
async def test_bodega_puede_crear_y_editar_recetas(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Caso explícito del preset confirmado: BODEGA tiene el mismo nivel
    que GERENTE en todo este módulo, incluida `recipes.manage`."""
    company, location, product, unit, ingredient, admin, roles = await _setup(db_session)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])
    headers = auth_header_for(bodega)

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad": "1",
                    "unit_of_measure_id": str(unit.id),
                }
            ],
        },
        headers=headers,
    )
    assert create_response.status_code == 201

    edit_response = await client.patch(
        f"/api/v1/recipes/{create_response.json()['id']}",
        json={
            "rendimiento_porciones": 2,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad": "2",
                    "unit_of_measure_id": str(unit.id),
                }
            ],
        },
        headers=headers,
    )
    assert edit_response.status_code == 200
