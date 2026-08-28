"""
Tests de contrato HTTP de CRUD de ingredients (10_MODULE_04_SPEC.md v1.3
§D, §H). Company-scoped desde la corrección v1.3 (post-Incremento 2) — antes
era location-scoped, ver `domain/ingredients/models.py` para el motivo del
cambio. Mismo patrón estándar de `tests/api/test_units_of_measure.py`.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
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
async def test_admin_crea_ingrediente(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company, nombre="kg")
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/ingredients",
        json={"nombre": "Tomate", "unit_of_measure_id": str(unit.id)},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["nombre"] == "Tomate"
    assert body["company_id"] == str(company.id)
    assert body["unit_of_measure_id"] == str(unit.id)
    assert body["activo"] is True
    assert "location_id" not in body
    assert "stock_actual" not in body


@pytest.mark.asyncio
async def test_crear_ingrediente_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/ingredients",
        json={"nombre": "", "unit_of_measure_id": str(unit.id)},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_ingrediente_con_unidad_de_medida_de_otra_empresa_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    admin_a, _ = await _admin(db_session, company_a, location_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    unit_b = await make_unit_of_measure(db_session, company_b)

    response = await client.post(
        "/api/v1/ingredients",
        json={"nombre": "Tomate", "unit_of_measure_id": str(unit_b.id)},
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_editar_ingrediente_cambia_nombre(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Tomate Viejo")
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/ingredients/{ingredient.id}",
        json={"nombre": "Tomate Nuevo"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    assert response.json()["nombre"] == "Tomate Nuevo"


@pytest.mark.asyncio
async def test_desactivar_y_reactivar_ingrediente(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    deactivate_response = await client.post(
        f"/api/v1/ingredients/{ingredient.id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["activo"] is False

    activate_response = await client.post(
        f"/api/v1/ingredients/{ingredient.id}/activate", headers=headers
    )
    assert activate_response.status_code == 200
    assert activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_listar_ingredientes_de_la_empresa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    await make_ingredient(db_session, company, unit, nombre="Tomate")
    await make_ingredient(db_session, company, unit, nombre="Cebolla")
    admin, _ = await _admin(db_session, company, location)

    response = await client.get("/api/v1/ingredients", headers=auth_header_for(admin))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {i["nombre"] for i in body["items"]} == {"Tomate", "Cebolla"}


@pytest.mark.asyncio
async def test_empresa_a_no_ve_ingredientes_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    unit_a = await make_unit_of_measure(db_session, company_a)
    await make_ingredient(db_session, company_a, unit_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get("/api/v1/ingredients", headers=auth_header_for(admin_b))
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_editar_ingrediente_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    unit_a = await make_unit_of_measure(db_session, company_a)
    ingredient_a = await make_ingredient(db_session, company_a, unit_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.patch(
        f"/api/v1/ingredients/{ingredient_a.id}",
        json={"nombre": "Hackeado"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_editar_ingrediente_inexistente_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/ingredients/{uuid.uuid4()}",
        json={"nombre": "No existe"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 404
