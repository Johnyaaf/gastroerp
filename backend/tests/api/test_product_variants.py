"""Tests de variantes de producto (04_MODULE_01_SPEC.md §D.8)."""

import uuid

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
async def test_eliminar_variante_con_order_item_asociado_devuelve_409_legible(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Fix puntual (no Módulo 03): la FK real `fk_order_items_product_variant_id`
    ya protege los datos (ON DELETE por default de Postgres, NO ACTION,
    verificado contra `gastroerp_test`) — lo que faltaba era traducir la
    `IntegrityError` cruda a un 409 legible en vez de un 500 sin manejar."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    # Calculado una sola vez: el fix bajo prueba hace `session.rollback()`
    # dentro de la misma sesión que comparten los factories de este test
    # (patrón SAVEPOINT de `db_session`), lo que expira el objeto ORM
    # `admin` en memoria — volver a tocar sus atributos después del rollback
    # (ej. llamando `auth_header_for(admin)` de nuevo) dispararía una carga
    # perezosa fuera de un contexto async válido. No es un problema del fix,
    # es del fixture de test compartiendo sesión; se evita reusando el
    # header ya calculado.
    headers = auth_header_for(admin)
    product = await _create_product(client, admin, category)

    create_response = await client.post(
        f"/api/v1/products/{product['id']}/variants",
        json={"nombre": "Grande"},
        headers=headers,
    )
    variant_id = create_response.json()["id"]

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {
                    "client_request_id": str(uuid.uuid4()),
                    "product_id": product["id"],
                    "product_variant_id": variant_id,
                    "cantidad": "1",
                }
            ],
        },
        headers=headers,
    )
    assert order_response.status_code == 201

    delete_response = await client.delete(
        f"/api/v1/products/{product['id']}/variants/{variant_id}", headers=headers
    )
    assert delete_response.status_code == 409
    assert "ventas asociadas" in delete_response.json()["detail"]

    # La variante NO se borró: la transacción abortada por la FK se
    # revirtió (rollback) antes de responder, no dejó la sesión inutilizable
    # ni la variante en un estado intermedio.
    list_response = await client.get(
        f"/api/v1/products/{product['id']}/variants", headers=headers
    )
    assert list_response.json()["total"] == 1
    assert list_response.json()["items"][0]["id"] == variant_id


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
