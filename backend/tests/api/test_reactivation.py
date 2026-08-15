"""
Tests de reactivación (`POST .../activate`) para las entidades que solo
tenían "Desactivar" en 04_MODULE_01_SPEC.md — decisión explícita del Product
Owner para evitar que una desactivación quede sin forma de revertirse vía API.
Mismo patrón que `deactivate`: RBAC, auditoría, aislamiento por empresa.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_category,
    make_company,
    make_location,
    make_user,
    seed_company,
)


@pytest.mark.asyncio
async def test_reactivar_local(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])

    await client.post(f"/api/v1/locations/{location_1.id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/locations/{location_1.id}/activate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_categoria(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    category_response = await client.post(
        "/api/v1/categories", json={"nombre": "Bebidas"}, headers=auth_header_for(admin)
    )
    category_id = category_response.json()["id"]
    await client.post(f"/api/v1/categories/{category_id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/categories/{category_id}/activate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_mesa(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    table_response = await client.post(
        "/api/v1/tables",
        json={"location_id": str(location.id), "numero": 1, "capacidad": 4},
        headers=auth_header_for(admin),
    )
    table_id = table_response.json()["id"]
    await client.post(f"/api/v1/tables/{table_id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(f"/api/v1/tables/{table_id}/activate", headers=auth_header_for(admin))
    assert response.status_code == 200
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_medio_de_pago(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    pm1 = (
        await client.post(
            "/api/v1/payment-methods",
            json={"nombre": "Efectivo", "tipo": "efectivo"},
            headers=auth_header_for(admin),
        )
    ).json()
    await client.post(
        "/api/v1/payment-methods",
        json={"nombre": "Débito", "tipo": "tarjeta"},
        headers=auth_header_for(admin),
    )
    await client.post(f"/api/v1/payment-methods/{pm1['id']}/deactivate", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/payment-methods/{pm1['id']}/activate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_terminal(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    terminal_response = await client.post(
        "/api/v1/pos-terminals",
        json={"location_id": str(location.id), "nombre": "Terminal 1"},
        headers=auth_header_for(admin),
    )
    terminal_id = terminal_response.json()["id"]
    await client.post(f"/api/v1/pos-terminals/{terminal_id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/pos-terminals/{terminal_id}/activate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_grupo_de_modificadores_y_modificador(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    group_id = group_response.json()["id"]
    modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers",
        json={"nombre": "Extra queso"},
        headers=auth_header_for(admin),
    )
    modifier_id = modifier_response.json()["id"]

    await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers/{modifier_id}/deactivate",
        headers=auth_header_for(admin),
    )
    await client.post(f"/api/v1/modifier-groups/{group_id}/deactivate", headers=auth_header_for(admin))

    modifier_activate_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers/{modifier_id}/activate",
        headers=auth_header_for(admin),
    )
    group_activate_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/activate", headers=auth_header_for(admin)
    )
    assert modifier_activate_response.status_code == 200
    assert modifier_activate_response.json()["activo"] is True
    assert group_activate_response.status_code == 200
    assert group_activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_usuario(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    await client.post(f"/api/v1/users/{cajero.id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(f"/api/v1/users/{cajero.id}/activate", headers=auth_header_for(admin))
    assert response.status_code == 200
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_reactivar_requiere_permiso_de_gestion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    category_response = await client.post(
        "/api/v1/categories", json={"nombre": "Bebidas"}, headers=auth_header_for(admin)
    )
    category_id = category_response.json()["id"]
    await client.post(f"/api/v1/categories/{category_id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/categories/{category_id}/activate", headers=auth_header_for(cajero)
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_reactivar_categoria_de_otra_empresa_es_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    category_b = await make_category(db_session, company_b)

    response = await client.post(
        f"/api/v1/categories/{category_b.id}/activate", headers=auth_header_for(admin_a)
    )
    assert response.status_code == 404
