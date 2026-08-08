"""Tests de mesas (04_MODULE_01_SPEC.md §D.10, §F, §K)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_admin_crea_mesa(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert response.json()["estado"] == "libre"
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_numero_duplicado_en_mismo_local_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin),
    )
    response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 2},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_mismo_numero_en_locales_distintos_es_valido(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])

    r1 = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location_1.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin),
    )
    r2 = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location_2.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin),
    )
    assert r1.status_code == 201
    assert r2.status_code == 201


@pytest.mark.asyncio
async def test_capacidad_cero_es_rechazada(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 0},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_cocina_solo_puede_leer_mesas(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])

    read_response = await client.get("/api/v1/tables", headers=auth_header_for(cocina))
    assert read_response.status_code == 200

    write_response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(cocina),
    )
    assert write_response.status_code == 403


@pytest.mark.asyncio
async def test_desactivar_mesa(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin),
    )
    table_id = create_response.json()["id"]

    response = await client.post(
        f"/api/v1/tables/{table_id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False


@pytest.mark.asyncio
async def test_empresa_a_no_puede_crear_mesa_en_local_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)

    response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location_b.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 404
