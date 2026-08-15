"""Tests de GET /api/v1/auth/me."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_me_devuelve_usuario_autenticado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session, razon_social="Restaurante Test")
    location = await make_location(db_session, company, nombre="Local Centro")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location], nombre="Ana Admin")

    response = await client.get("/api/v1/auth/me", headers=auth_header_for(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["id"] == str(admin.id)
    assert body["user"]["nombre"] == "Ana Admin"
    assert body["user"]["email"] == admin.email
    assert body["user"]["activo"] is True
    assert body["company"]["id"] == str(company.id)
    assert body["company"]["razon_social"] == "Restaurante Test"
    assert body["role"]["code"] == "ADMIN"
    assert body["is_admin"] is True


@pytest.mark.asyncio
async def test_me_devuelve_permisos_efectivos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.get("/api/v1/auth/me", headers=auth_header_for(admin))

    permissions = response.json()["permissions"]
    assert "users.create" in permissions
    assert "roles.manage_permissions" in permissions
    assert permissions == sorted(permissions)


@pytest.mark.asyncio
async def test_me_devuelve_locales_autorizados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_1, location_2])

    response = await client.get("/api/v1/auth/me", headers=auth_header_for(gerente))

    location_ids = {loc["id"] for loc in response.json()["locations"]}
    assert location_ids == {str(location_1.id), str(location_2.id)}
    assert response.json()["is_admin"] is False


@pytest.mark.asyncio
async def test_me_usuario_desactivado_no_puede_usar_me(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, _ = await make_user(db_session, company, roles["CAJERO"], [location], activo=False)

    response = await client.get("/api/v1/auth/me", headers=auth_header_for(user))

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_me_no_filtra_datos_de_otra_empresa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")

    response = await client.get("/api/v1/auth/me", headers=auth_header_for(admin_a))

    assert response.status_code == 200
    assert response.json()["company"]["id"] == str(company_a.id)
    assert response.json()["company"]["id"] != str(company_b.id)


@pytest.mark.asyncio
async def test_me_usuario_sin_permisos(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    revoke_response = await client.patch(
        f"/api/v1/roles/{roles['CAJERO'].id}/permissions",
        json={"permissions": []},
        headers=auth_header_for(admin),
    )
    assert revoke_response.status_code == 200

    response = await client.get("/api/v1/auth/me", headers=auth_header_for(cajero))

    assert response.status_code == 200
    assert response.json()["permissions"] == []


@pytest.mark.asyncio
async def test_me_refleja_cambio_de_permisos_sin_modificar_el_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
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
    gerente_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}

    before_response = await client.get("/api/v1/auth/me", headers=gerente_headers)
    assert "users.create" in before_response.json()["permissions"]

    await client.patch(
        f"/api/v1/roles/{roles['GERENTE'].id}/permissions",
        json={"permissions": ["users.view"]},
        headers=auth_header_for(admin),
    )

    after_response = await client.get("/api/v1/auth/me", headers=gerente_headers)
    assert after_response.json()["permissions"] == ["users.view"]
