"""
Tests de aislamiento multi-tenant. Política obligatoria: un recurso de otra
empresa responde 404 (nunca 403), para no confirmar su existencia.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_empresa_a_no_puede_consultar_usuario_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    user_b, _ = await make_user(db_session, company_b, roles_b["CAJERO"], [location_b])

    response = await client.get(
        f"/api/v1/users/{user_b.id}", headers=auth_header_for(admin_a)
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_empresa_a_no_puede_modificar_usuario_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    user_b, _ = await make_user(db_session, company_b, roles_b["CAJERO"], [location_b])

    response = await client.patch(
        f"/api/v1/users/{user_b.id}",
        json={"nombre": "Nombre Hackeado"},
        headers=auth_header_for(admin_a),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_empresa_a_no_puede_desactivar_usuario_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    user_b, _ = await make_user(db_session, company_b, roles_b["CAJERO"], [location_b])

    response = await client.post(
        f"/api/v1/users/{user_b.id}/deactivate", headers=auth_header_for(admin_a)
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_empresa_a_no_puede_asignar_rol_de_empresa_b_a_su_propio_usuario(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])
    target_user_a, _ = await make_user(db_session, company_a, roles_a["CAJERO"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    roles_b = await seed_company(db_session, company_b)

    response = await client.patch(
        f"/api/v1/users/{target_user_a.id}",
        json={"role_id": str(roles_b["GERENTE"].id)},
        headers=auth_header_for(admin_a),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_empresa_a_no_puede_crear_usuario_con_local_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)

    response = await client.post(
        "/api/v1/users",
        json={
            "nombre": "Nuevo",
            "email": "nuevo@empresaa.com",
            "password": "clave-segura-123",
            "role_id": str(roles_a["CAJERO"].id),
            "location_ids": [str(location_b.id)],
        },
        headers=auth_header_for(admin_a),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_empresa_a_no_ve_usuarios_de_empresa_b_en_el_listado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    user_b, _ = await make_user(db_session, company_b, roles_b["CAJERO"], [location_b])

    response = await client.get("/api/v1/users", headers=auth_header_for(admin_a))

    assert response.status_code == 200
    ids = {u["id"] for u in response.json()["items"]}
    assert str(user_b.id) not in ids
