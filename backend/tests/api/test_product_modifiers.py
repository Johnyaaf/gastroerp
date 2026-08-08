"""Tests de asociación producto <-> grupo de modificadores (03_DATABASE.md §3)."""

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


async def _create_product(client, admin, category):
    response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Hamburguesa",
            "sku": "HAMB-MOD-001",
            "category_id": str(category.id),
            "precio_venta": "5000",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    return response.json()


async def _create_modifier_group(client, admin):
    response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_asociar_grupo_a_producto(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)
    group = await _create_modifier_group(client, admin)

    response = await client.post(
        f"/api/v1/products/{product['id']}/modifier-groups",
        json={"modifier_group_id": group["id"]},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert response.json()["product_variant_id"] is None


@pytest.mark.asyncio
async def test_asociar_mismo_grupo_dos_veces_sin_variante_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)
    group = await _create_modifier_group(client, admin)

    await client.post(
        f"/api/v1/products/{product['id']}/modifier-groups",
        json={"modifier_group_id": group["id"]},
        headers=auth_header_for(admin),
    )
    response = await client.post(
        f"/api/v1/products/{product['id']}/modifier-groups",
        json={"modifier_group_id": group["id"]},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_asociar_mismo_grupo_a_producto_y_a_una_variante_especifica(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)
    group = await _create_modifier_group(client, admin)

    variant_response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    variant_id = variant_response.json()["id"]

    r1 = await client.post(
        f"/api/v1/products/{product['id']}/modifier-groups",
        json={"modifier_group_id": group["id"]},
        headers=auth_header_for(admin),
    )
    r2 = await client.post(
        f"/api/v1/products/{product['id']}/modifier-groups",
        json={"modifier_group_id": group["id"], "product_variant_id": variant_id},
        headers=auth_header_for(admin),
    )
    assert r1.status_code == 201
    assert r2.status_code == 201


@pytest.mark.asyncio
async def test_desasociar_grupo(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)
    group = await _create_modifier_group(client, admin)

    attach_response = await client.post(
        f"/api/v1/products/{product['id']}/modifier-groups",
        json={"modifier_group_id": group["id"]},
        headers=auth_header_for(admin),
    )
    association_id = attach_response.json()["id"]

    detach_response = await client.delete(
        f"/api/v1/products/{product['id']}/modifier-groups/{association_id}",
        headers=auth_header_for(admin),
    )
    assert detach_response.status_code == 204

    list_response = await client.get(
        f"/api/v1/products/{product['id']}/modifier-groups", headers=auth_header_for(admin)
    )
    assert list_response.json() == []


@pytest.mark.asyncio
async def test_asociar_grupo_de_otra_empresa_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    category_a = await make_category(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])
    product_a = await _create_product(client, admin_a, category_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    admin_b, _ = await make_user(db_session, company_b, roles_b["ADMIN"], [location_b])
    group_b = await _create_modifier_group(client, admin_b)

    response = await client.post(
        f"/api/v1/products/{product_a['id']}/modifier-groups",
        json={"modifier_group_id": group_b["id"]},
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 404
