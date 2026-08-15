"""Tests de variantes de producto (04_MODULE_01_SPEC.md §D.8)."""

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


async def _create_product(client, admin, category, **overrides):
    payload = {
        "nombre": "Bebida",
        "sku": "BEB-VAR-001",
        "category_id": str(category.id),
        "precio_venta": "1500",
        "requiere_preparacion": False,
    }
    payload.update(overrides)
    response = await client.post("/api/v1/products", json=payload, headers=auth_header_for(admin))
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_crear_variante(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)

    response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande", "precio_venta_override": "2500"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Grande"


@pytest.mark.asyncio
async def test_nombre_de_variante_duplicado_en_mismo_producto(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)

    await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_mismo_nombre_de_variante_en_productos_distintos_es_valido(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product_1 = await _create_product(client, admin, category, sku="SKU-1")
    product_2 = await _create_product(client, admin, category, sku="SKU-2")

    r1 = await client.post(
        f"/api/v1/products/{product_1['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    r2 = await client.post(
        f"/api/v1/products/{product_2['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    assert r1.status_code == 201
    assert r2.status_code == 201


@pytest.mark.asyncio
async def test_editar_variante(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)

    create_response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    variant_id = create_response.json()["id"]

    update_response = await client.patch(
        f"/api/v1/products/{product['id']}/variants/{variant_id}",
        json={"precio_venta_override": "3000"},
        headers=auth_header_for(admin),
    )
    assert update_response.status_code == 200
    assert update_response.json()["precio_venta_override"] == "3000"


@pytest.mark.asyncio
async def test_eliminar_variante(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    product = await _create_product(client, admin, category)

    create_response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(admin),
    )
    variant_id = create_response.json()["id"]

    delete_response = await client.delete(
        f"/api/v1/products/{product['id']}/variants/{variant_id}", headers=auth_header_for(admin)
    )
    assert delete_response.status_code == 204

    list_response = await client.get(
        f"/api/v1/products/{product['id']}/variants", headers=auth_header_for(admin)
    )
    assert list_response.json()["items"] == []
    assert list_response.json()["total"] == 0


@pytest.mark.asyncio
async def test_garzon_no_puede_crear_variante(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])
    product = await _create_product(client, admin, category)

    response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=auth_header_for(garzon),
    )
    assert response.status_code == 403
