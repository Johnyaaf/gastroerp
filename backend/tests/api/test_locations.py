"""
Tests de aislamiento por local (user_locations). Diseño autorizado
explícitamente por el Product Owner para este incremento (no había spec de
esta tabla en los documentos previos).
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_usuario_con_un_local(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    response = await client.get(f"/api/v1/users/{user.id}", headers=auth_header_for(admin))

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_usuario_con_varios_locales(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Multi Local",
            "email": "multi@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [str(location_1.id), str(location_2.id)],
        },
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201


@pytest.mark.asyncio
async def test_gerente_accede_a_usuario_de_su_local(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    response = await client.get(f"/api/v1/users/{cajero.id}", headers=auth_header_for(gerente))

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_gerente_no_accede_a_usuario_de_otro_local(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_gerente = await make_location(db_session, company, nombre="Local Gerente")
    location_otro = await make_location(db_session, company, nombre="Otro Local")
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_gerente])
    cajero_otro_local, _ = await make_user(db_session, company, roles["CAJERO"], [location_otro])

    response = await client.get(
        f"/api/v1/users/{cajero_otro_local.id}", headers=auth_header_for(gerente)
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_gerente_no_puede_asignar_local_que_no_tiene_autorizado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_gerente = await make_location(db_session, company, nombre="Local Gerente")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_gerente])

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Nuevo",
            "email": "nuevo@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [str(location_ajeno.id)],
        },
        headers=auth_header_for(gerente),
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_no_se_puede_dejar_usuario_sin_local_autorizado_al_crear(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Sin Local",
            "email": "sinlocal@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [],
        },
        headers=auth_header_for(admin),
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_no_se_puede_dejar_usuario_sin_local_autorizado_al_editar(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    response = await client.patch(
        f"/api/v1/users/{cajero.id}",
        json={"location_ids": []},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_admin_accede_a_usuario_de_cualquier_local_de_su_empresa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_admin = await make_location(db_session, company, nombre="Local Admin")
    location_otro = await make_location(db_session, company, nombre="Otro Local")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_admin])
    cajero_otro_local, _ = await make_user(db_session, company, roles["CAJERO"], [location_otro])

    response = await client.get(
        f"/api/v1/users/{cajero_otro_local.id}", headers=auth_header_for(admin)
    )

    assert response.status_code == 200
