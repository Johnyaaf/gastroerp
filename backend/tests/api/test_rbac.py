"""
Tests de RBAC: permisos resueltos server-side en cada request, nunca desde
el JWT (decisión CERRADA por el Product Owner).
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_admin_puede_editar_matriz_de_permisos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.patch(
        f"/api/v1/roles/{roles['CAJERO'].id}/permissions",
        json={"permissions": ["users.view"]},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 200
    assert response.json()["permissions"] == ["users.view"]


@pytest.mark.asyncio
async def test_gerente_no_puede_editar_matriz_de_permisos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.patch(
        f"/api/v1/roles/{roles['CAJERO'].id}/permissions",
        json={"permissions": ["users.view"]},
        headers=auth_header_for(gerente),
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_rol_admin_no_es_editable(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.patch(
        f"/api/v1/roles/{roles['ADMIN'].id}/permissions",
        json={"permissions": []},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_rol_sin_permisos_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    # CAJERO no tiene permisos en el preset por defecto (04_MODULE_01_SPEC.md §I).
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    response = await client.get("/api/v1/users", headers=auth_header_for(cajero))

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_permiso_concedido_habilita_la_accion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    grant_response = await client.patch(
        f"/api/v1/roles/{roles['CAJERO'].id}/permissions",
        json={"permissions": ["users.view"]},
        headers=auth_header_for(admin),
    )
    assert grant_response.status_code == 200

    response = await client.get("/api/v1/users", headers=auth_header_for(cajero))
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_permiso_retirado_bloquea_la_accion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    # GERENTE tiene users.create por preset; se lo retiramos.
    revoke_response = await client.patch(
        f"/api/v1/roles/{roles['GERENTE'].id}/permissions",
        json={"permissions": ["users.view"]},
        headers=auth_header_for(admin),
    )
    assert revoke_response.status_code == 200

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Nuevo",
            "email": "nuevo@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [str(location.id)],
        },
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_cambio_de_permisos_se_refleja_sin_modificar_el_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    El test crítico de la autorización: 1) login, 2) obtener token,
    3) cambiar permisos del rol, 4) reusar el mismo access token,
    5) verificar que la autorización usa los permisos ACTUALES del servidor.
    """
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    gerente, gerente_password = await make_user(
        db_session, company, roles["GERENTE"], [location]
    )

    login_response = await client.post(
        "/api/v1/auth/login", json={"email": gerente.email, "password": gerente_password}
    )
    assert login_response.status_code == 200
    gerente_token = login_response.json()["access_token"]
    gerente_headers = {"Authorization": f"Bearer {gerente_token}"}

    # Con el preset por defecto, GERENTE puede crear usuarios.
    pre_change_response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Antes Del Cambio",
            "email": "antes@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [str(location.id)],
        },
        headers=gerente_headers,
    )
    assert pre_change_response.status_code == 201

    # ADMIN le retira users.create al rol GERENTE.
    revoke_response = await client.patch(
        f"/api/v1/roles/{roles['GERENTE'].id}/permissions",
        json={"permissions": ["users.view"]},
        headers=auth_header_for(admin),
    )
    assert revoke_response.status_code == 200

    # Mismo token, sin volver a loguearse: debe reflejar el permiso actual.
    post_change_response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Despues Del Cambio",
            "email": "despues@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["CAJERO"].id),
            "location_ids": [str(location.id)],
        },
        headers=gerente_headers,
    )
    assert post_change_response.status_code == 403


@pytest.mark.asyncio
async def test_gerente_no_puede_asignar_rol_admin(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Aspirante Admin",
            "email": "aspirante@test.com",
            "password": "clave-segura-123",
            "role_id": str(roles["ADMIN"].id),
            "location_ids": [str(location.id)],
        },
        headers=auth_header_for(gerente),
    )

    assert response.status_code == 403
