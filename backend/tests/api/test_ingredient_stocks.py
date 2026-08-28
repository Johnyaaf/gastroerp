"""
Tests de contrato HTTP de `GET /api/v1/ingredients/{id}/stocks`
(10_MODULE_04_SPEC.md v1.5 §D, §H, §K.4, Incremento 4). Solo lectura —
primer endpoint real que exige `inventory.view`.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_ingredient_stock,
    make_location,
    make_unit_of_measure,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
async def test_lista_stocks_de_un_ingrediente(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Harina")
    await make_ingredient_stock(db_session, ingredient, location_1, stock_actual=Decimal("10"))
    await make_ingredient_stock(db_session, ingredient, location_2, stock_actual=Decimal("20"))
    admin, _ = await _admin(db_session, company, location_1)

    response = await client.get(
        f"/api/v1/ingredients/{ingredient.id}/stocks", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {Decimal(i["stock_actual"]) for i in body["items"]} == {Decimal("10"), Decimal("20")}


@pytest.mark.asyncio
async def test_filtra_stocks_por_location_id(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    await make_ingredient_stock(db_session, ingredient, location_1, stock_actual=Decimal("10"))
    await make_ingredient_stock(db_session, ingredient, location_2, stock_actual=Decimal("20"))
    admin, _ = await _admin(db_session, company, location_1)

    response = await client.get(
        f"/api/v1/ingredients/{ingredient.id}/stocks",
        params={"location_id": str(location_1.id)},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["location_id"] == str(location_1.id)


@pytest.mark.asyncio
async def test_stocks_de_ingrediente_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    admin_a, _ = await _admin(db_session, company_a, location_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    unit_b = await make_unit_of_measure(db_session, company_b)
    ingredient_b = await make_ingredient(db_session, company_b, unit_b)

    response = await client.get(
        f"/api/v1/ingredients/{ingredient_b.id}/stocks", headers=auth_header_for(admin_a)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_ingrediente_inexistente_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.get(
        f"/api/v1/ingredients/{uuid.uuid4()}/stocks", headers=auth_header_for(admin)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_gerente_solo_ve_stocks_de_sus_locales_autorizados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    await make_ingredient_stock(db_session, ingredient, location_autorizado, stock_actual=Decimal("5"))
    await make_ingredient_stock(db_session, ingredient, location_ajeno, stock_actual=Decimal("50"))

    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.get(
        f"/api/v1/ingredients/{ingredient.id}/stocks", headers=auth_header_for(gerente)
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["location_id"] == str(location_autorizado.id)


@pytest.mark.asyncio
async def test_admin_ve_stocks_de_todos_los_locales_sin_restriccion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    await make_ingredient_stock(db_session, ingredient, location_1)
    await make_ingredient_stock(db_session, ingredient, location_2)
    admin, _ = await _admin(db_session, company, location_1)

    response = await client.get(
        f"/api/v1/ingredients/{ingredient.id}/stocks", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
