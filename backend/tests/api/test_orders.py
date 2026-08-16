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
    from gastroerp.domain.products.models import ProductModifier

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
    db_session.add(
        ProductModifier(
            id=uuid.uuid4(), product_id=product.id, product_variant_id=None, modifier_group_id=group.id
        )
    )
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
    assert body["items"][0]["modifiers"] == [
        {"modifier_id": str(modifier.id), "precio_adicional": "300.00"}
    ]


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


# --------------------------------------------------------------------------
# Incremento 2: envío a comanda, estados de cocina, entrega, cancelación
# escalonada (06_MODULE_02_SPEC.md §H, §J).
# --------------------------------------------------------------------------


async def _create_order_with_item(client: AsyncClient, headers: dict, location_id: str, product_id: str) -> dict:
    response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": location_id,
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": product_id, "cantidad": "1"}
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_send_to_kitchen_transiciona_a_recibido(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "recibido"

    order_response = await client.get(f"/api/v1/orders/{order['id']}", headers=headers)
    assert order_response.json()["estado_servicio"] == "en_preparacion"


@pytest.mark.asyncio
async def test_send_to_kitchen_dos_veces_da_409(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_kitchen_status_avanza_hasta_listo(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    en_preparacion = await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=headers,
    )
    assert en_preparacion.status_code == 200
    assert en_preparacion.json()["estado"] == "en_preparacion"

    listo = await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=headers,
    )
    assert listo.status_code == 200
    assert listo.json()["estado"] == "listo"


@pytest.mark.asyncio
async def test_kitchen_status_salto_no_adyacente_da_409(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    # El ítem sigue en 'nuevo' — nunca se envió a comanda.

    response = await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=headers,
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_kitchen_status_valor_invalido_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "entregado"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_deliver_transiciona_a_entregado_y_orden_a_servida(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=headers,
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=headers,
    )

    response = await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=headers)
    assert response.status_code == 200
    assert response.json()["estado"] == "entregado"

    order_response = await client.get(f"/api/v1/orders/{order['id']}", headers=headers)
    assert order_response.json()["estado_servicio"] == "servida"


@pytest.mark.asyncio
async def test_agregar_item_a_orden_servida_la_vuelve_a_en_preparacion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """06_MODULE_02_SPEC.md §E (v1.4): agregar un ítem a una orden SERVIDA
    está permitido y dispara la vuelta automática a EN_PREPARACION."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    product_postre = await make_product(db_session, company, category, nombre="Postre")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=headers,
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=headers,
    )
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=headers)

    mid_response = await client.get(f"/api/v1/orders/{order['id']}", headers=headers)
    assert mid_response.json()["estado_servicio"] == "servida"

    add_response = await client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={
            "client_request_id": str(uuid.uuid4()),
            "product_id": str(product_postre.id),
            "cantidad": "1",
        },
        headers=headers,
    )
    assert add_response.status_code == 201
    assert add_response.json()["estado"] == "nuevo"

    final_response = await client.get(f"/api/v1/orders/{order['id']}", headers=headers)
    assert final_response.json()["estado_servicio"] == "en_preparacion"


@pytest.mark.asyncio
async def test_deliver_item_no_listo_da_409(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_cancelar_item_en_preparacion_con_gerente_es_aceptado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await _create_order_with_item(client, auth_header_for(admin), str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=auth_header_for(admin)
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id), "cancelacion_detalle": "Cliente se retiró"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "cancelado"


@pytest.mark.asyncio
async def test_cancelar_item_en_preparacion_con_garzon_da_403(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await _create_order_with_item(client, auth_header_for(admin), str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=auth_header_for(admin)
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(garzon),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_cancelar_el_ultimo_item_pendiente_dispara_servida(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """06_MODULE_02_SPEC.md §K (v1.3): el gap reportado tras el Incremento 2
    — cancelar el último ítem pendiente de una orden (con al menos un ítem
    ya entregado) debe disparar el recálculo a SERVIDA, igual que una
    entrega lo hace."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product_1 = await make_product(db_session, company, category, nombre="Producto 1")
    product_2 = await make_product(db_session, company, category, nombre="Producto 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    headers = auth_header_for(admin)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product_1.id), "cantidad": "1"},
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product_2.id), "cantidad": "1"},
            ],
        },
        headers=headers,
    )
    order = order_response.json()
    item_1_id, item_2_id = order["items"][0]["id"], order["items"][1]["id"]

    for item_id in (item_1_id,):
        await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)
        await client.patch(
            f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
            json={"estado": "en_preparacion"},
            headers=headers,
        )
        await client.patch(
            f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
            json={"estado": "listo"},
            headers=headers,
        )
        await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=headers)

    mid_response = await client.get(f"/api/v1/orders/{order['id']}", headers=headers)
    assert mid_response.json()["estado_servicio"] == "en_preparacion"

    cancel_response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_2_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=headers,
    )
    assert cancel_response.status_code == 200

    final_response = await client.get(f"/api/v1/orders/{order['id']}", headers=headers)
    assert final_response.json()["estado_servicio"] == "servida"


# --------------------------------------------------------------------------
# Incremento 3: anulación completa de orden (06_MODULE_02_SPEC.md §H, §J, §K).
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancelar_orden_tipo_mesa_la_anula_y_libera_la_mesa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    table = await make_table(db_session, location)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mesa",
            "table_id": str(table.id),
        },
        headers=auth_header_for(admin),
    )
    order_id = order_response.json()["id"]

    response = await client.post(
        f"/api/v1/orders/{order_id}/cancel",
        json={"cancellation_reason_id": str(reason.id), "cancelacion_detalle": "Cliente se retiró"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["estado_servicio"] == "anulada"
    assert body["cancellation_reason_id"] == str(reason.id)
    assert body["anulada_por"] is not None

    table_response = await client.get("/api/v1/tables", params={"location_id": str(location.id)}, headers=auth_header_for(admin))
    tables = table_response.json()["items"]
    assert next(t for t in tables if t["id"] == str(table.id))["estado"] == "libre"


@pytest.mark.asyncio
async def test_cancelar_orden_cancela_items_no_terminales_en_cascada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await _create_order_with_item(client, auth_header_for(admin), str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["estado_servicio"] == "anulada"
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == item_id
    assert body["items"][0]["estado"] == "cancelado"
    assert body["items"][0]["cancellation_reason_id"] == str(reason.id)


@pytest.mark.asyncio
async def test_cancelar_orden_ya_anulada_da_409(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location.id), "tipo": "mostrador"},
        headers=auth_header_for(admin),
    )
    order_id = order_response.json()["id"]
    await client.post(
        f"/api/v1/orders/{order_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_agregar_item_a_orden_anulada_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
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
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location.id), "tipo": "mostrador"},
        headers=auth_header_for(admin),
    )
    order_id = order_response.json()["id"]
    await client.post(
        f"/api/v1/orders/{order_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order_id}/items",
        json={"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422
