"""Tests de estaciones de cocina (04_MODULE_01_SPEC.md §D.11)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_gerente_crea_estacion(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Cocina Caliente"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 201
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_bodega_solo_puede_leer_estaciones(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])

    read_response = await client.get("/api/v1/kitchen-stations", headers=auth_header_for(bodega))
    assert read_response.status_code == 200

    write_response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Barra"},
        headers=auth_header_for(bodega),
    )
    assert write_response.status_code == 403


@pytest.mark.asyncio
async def test_editar_estacion_toggle_activo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Despacho"},
        headers=auth_header_for(admin),
    )
    station_id = create_response.json()["id"]

    response = await client.patch(
        f"/api/v1/kitchen-stations/{station_id}",
        json={"activo": False},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False
