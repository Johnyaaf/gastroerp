"""
Tests de `UserResponse.location_ids` (gap cerrado a pedido del Product Owner
durante Frontend Bloque 2): antes de esto, `location_ids` solo se podía
escribir en POST/PATCH /users, nunca leerse de vuelta — bloqueaba precargar
el multi-select de "locales autorizados" al editar un usuario.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_get_usuario_devuelve_location_ids(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location_1, location_2])

    response = await client.get(f"/api/v1/users/{cajero.id}", headers=auth_header_for(admin))

    assert response.status_code == 200
    ids = set(response.json()["location_ids"])
    assert ids == {str(location_1.id), str(location_2.id)}


@pytest.mark.asyncio
async def test_listar_usuarios_devuelve_location_ids_por_usuario(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1])
    await make_user(db_session, company, roles["CAJERO"], [location_2])

    response = await client.get("/api/v1/users", headers=auth_header_for(admin))

    assert response.status_code == 200
    by_id = {u["id"]: u["location_ids"] for u in response.json()["items"]}
    assert by_id[str(admin.id)] == [str(location_1.id)]


@pytest.mark.asyncio
async def test_crear_usuario_devuelve_los_location_ids_enviados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Nuevo",
            "email": "nuevo-loc@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [str(location_1.id), str(location_2.id)],
        },
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    assert set(response.json()["location_ids"]) == {str(location_1.id), str(location_2.id)}


@pytest.mark.asyncio
async def test_editar_usuario_sin_tocar_locales_conserva_los_actuales_en_la_respuesta(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    response = await client.patch(
        f"/api/v1/users/{cajero.id}",
        json={"nombre": "Nombre Editado"},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 200
    assert response.json()["location_ids"] == [str(location.id)]


@pytest.mark.asyncio
async def test_editar_locales_de_usuario_devuelve_el_nuevo_conjunto(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location_1])

    response = await client.patch(
        f"/api/v1/users/{cajero.id}",
        json={"location_ids": [str(location_2.id)]},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 200
    assert response.json()["location_ids"] == [str(location_2.id)]
