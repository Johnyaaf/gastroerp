"""Tests de contrato HTTP de órdenes (06_MODULE_02_SPEC.md §H, §J, §K)."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    get_cancellation_reason,
    make_category,
    make_company,
    make_location,
    make_product,
    make_table,
    make_user,
    seed_company,
    seed_global_catalogs,
)


@pytest.mark.asyncio
async def test_crear_orden_tipo_mesa(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mesa",
            "table_id": str(table.id),
        },
        headers=auth_header_for(garzon),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["estado_servicio"] == "abierta"
    assert body["numero_diario"] == 1
    assert body["table_id"] == str(table.id)
    assert body["items"] == []


@pytest.mark.asyncio
async def test_crear_orden_mesa_sin_table_id_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location.id), "tipo": "mesa"},
        headers=auth_header_for(garzon),
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_segunda_orden_sobre_mesa_ocupada_da_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    payload = {
        "client_request_id": str(uuid.uuid4()),
        "location_id": str(location.id),
        "tipo": "mesa",
        "table_id": str(table.id),
    }
    first = await client.post("/api/v1/orders", json=payload, headers=auth_header_for(garzon))
    assert first.status_code == 201

    second_payload = {**payload, "client_request_id": str(uuid.uuid4())}
    second = await client.post("/api/v1/orders", json=second_payload, headers=auth_header_for(garzon))
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_reintento_con_mismo_client_request_id_devuelve_la_misma_orden(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    payload = {
        "client_request_id": str(uuid.uuid4()),
        "location_id": str(location.id),
        "tipo": "mesa",
        "table_id": str(table.id),
    }
    first = await client.post("/api/v1/orders", json=payload, headers=auth_header_for(garzon))
    second = await client.post("/api/v1/orders", json=payload, headers=auth_header_for(garzon))

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


@pytest.mark.asyncio
async def test_crear_orden_con_items_y_modificadores(client: AsyncClient, db_session: AsyncSession) -> None:
    from decimal import Decimal

    from gastroerp.domain.modifier_groups.models import Modifier, ModifierGroup

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("2000"))
    group = ModifierGroup(
        id=uuid.uuid4(),
        company_id=company.id,
        nombre="Extras",
        tipo_seleccion="multiple",
        obligatorio=False,
        min_selecciones=0,
        max_selecciones=3,
    )
    db_session.add(group)
    await db_session.flush()
    modifier = Modifier(
        id=uuid.uuid4(), modifier_group_id=group.id, nombre="Extra queso", precio_adicional=Decimal("300")
    )
    db_session.add(modifier)
    await db_session.flush()

    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {
                    "client_request_id": str(uuid.uuid4()),
                    "product_id": str(product.id),
                    "cantidad": "1",
                    "modifier_ids": [str(modifier.id)],
                }
            ],
        },
        headers=auth_header_for(garzon),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["total"] == "2300.00"
    assert len(body["items"]) == 1
    assert body["items"][0]["modifier_ids"] == [str(modifier.id)]


@pytest.mark.asyncio
async def test_agregar_item_a_orden_inexistente_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    from decimal import Decimal

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.post(
        f"/api/v1/orders/{uuid.uuid4()}/items",
        json={
            "client_request_id": str(uuid.uuid4()),
            "product_id": str(product.id),
            "cantidad": "1",
        },
        headers=auth_header_for(garzon),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_cancelar_item_desde_nuevo_es_aceptado(client: AsyncClient, db_session: AsyncSession) -> None:
    from decimal import Decimal

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {
                    "client_request_id": str(uuid.uuid4()),
                    "product_id": str(product.id),
                    "cantidad": "1",
                }
            ],
        },
        headers=auth_header_for(garzon),
    )
    order_id = order_response.json()["id"]
    item_id = order_response.json()["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order_id}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(garzon),
    )

    assert response.status_code == 200
    assert response.json()["estado"] == "cancelado"


@pytest.mark.asyncio
async def test_cancelar_item_ya_entregado_es_rechazado(client: AsyncClient, db_session: AsyncSession) -> None:
    """El item nunca puede llegar a `entregado` en este incremento (no hay
    endpoint de transición todavía) — se simula directamente en la fila para
    verificar que la vía de cancelación queda cerrada sin excepción."""
    from decimal import Decimal

    from gastroerp.domain.orders.models import OrderItem

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {
                    "client_request_id": str(uuid.uuid4()),
                    "product_id": str(product.id),
                    "cantidad": "1",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    order_id = order_response.json()["id"]
    item_id = order_response.json()["items"][0]["id"]

    item = await db_session.get(OrderItem, uuid.UUID(item_id))
    assert item is not None
    item.estado = "entregado"
    await db_session.commit()

    response = await client.post(
        f"/api/v1/orders/{order_id}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 409


@pytest.mark.asyncio
async def test_get_orden_de_otra_empresa_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    garzon_a, _ = await make_user(db_session, company_a, roles_a["GARZON"], [location_a])

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location_a.id),
            "tipo": "mostrador",
        },
        headers=auth_header_for(garzon_a),
    )
    order_id = order_response.json()["id"]

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    garzon_b, _ = await make_user(db_session, company_b, roles_b["GARZON"], [location_b])

    response = await client.get(f"/api/v1/orders/{order_id}", headers=auth_header_for(garzon_b))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_listar_ordenes_filtra_por_estado_y_local(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])

    await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location_1.id), "tipo": "mostrador"},
        headers=auth_header_for(admin),
    )
    await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location_2.id), "tipo": "mostrador"},
        headers=auth_header_for(admin),
    )

    response = await client.get(
        "/api/v1/orders", params={"location_id": str(location_1.id)}, headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["location_id"] == str(location_1.id)
