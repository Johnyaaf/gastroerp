"""
Tests de contrato HTTP de CRUD de units_of_measure (10_MODULE_04_SPEC.md
§D, §H, Incremento 1). Company-scoped, mismo patrón estándar de
`tests/api/test_payment_methods.py`.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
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
async def test_admin_crea_unidad_de_medida(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/units-of-measure", json={"nombre": "kg"}, headers=auth_header_for(admin)
    )

    assert response.status_code == 201
    body = response.json()
    assert body["nombre"] == "kg"
    assert body["activo"] is True


@pytest.mark.asyncio
async def test_crear_unidad_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/units-of-measure", json={"nombre": ""}, headers=auth_header_for(admin)
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_listar_unidades_de_medida(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_unit_of_measure(db_session, company, nombre="kg")
    await make_unit_of_measure(db_session, company, nombre="g")
    admin, _ = await _admin(db_session, company, location)

    response = await client.get("/api/v1/units-of-measure", headers=auth_header_for(admin))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2


@pytest.mark.asyncio
async def test_editar_unidad_cambia_el_nombre(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company, nombre="Kilo")
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/units-of-measure/{unit.id}", json={"nombre": "kg"}, headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["nombre"] == "kg"


@pytest.mark.asyncio
async def test_editar_unidad_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/units-of-measure/{unit.id}", json={"nombre": ""}, headers=auth_header_for(admin)
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_desactivar_y_reactivar_unidad(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    deactivate_response = await client.post(
        f"/api/v1/units-of-measure/{unit.id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["activo"] is False

    activate_response = await client.post(
        f"/api/v1/units-of-measure/{unit.id}/activate", headers=headers
    )
    assert activate_response.status_code == 200
    assert activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_empresa_a_no_ve_unidades_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    await make_unit_of_measure(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get("/api/v1/units-of-measure", headers=auth_header_for(admin_b))
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_editar_unidad_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    unit_a = await make_unit_of_measure(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.patch(
        f"/api/v1/units-of-measure/{unit_a.id}",
        json={"nombre": "Hackeada"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_editar_unidad_inexistente_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/units-of-measure/{uuid.uuid4()}",
        json={"nombre": "No existe"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 404
