"""
Tests de RBAC de órdenes (06_MODULE_02_SPEC.md §G, §L "Permisos"): un test
positivo y uno negativo por cada uno de los 7 códigos. `orders.cancel` sigue
sin caso de uso (Incremento 3, anulación de orden completa) — se verifica
solo a nivel de preset, es lo único observable en este incremento.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from gastroerp.domain.permissions.models import Permission, RolePermission
from gastroerp.domain.roles.models import Role
from tests.conftest import (
    auth_header_for,
    get_cancellation_reason,
    make_category,
    make_company,
    make_location,
    make_product,
    make_user,
    seed_company,
    seed_global_catalogs,
)

ORDERS_PERMISSION_CODES = (
    "orders.create",
    "orders.view",
    "orders.cancel",
    "order_items.manage",
    "order_items.update_kitchen_status",
    "order_items.deliver",
    "order_items.cancel_in_progress",
)


def test_los_7_codigos_estan_en_el_catalogo() -> None:
    for code in ORDERS_PERMISSION_CODES:
        assert code in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", ORDERS_PERMISSION_CODES, ()),
        ("GERENTE", ORDERS_PERMISSION_CODES, ()),
        (
            "CAJERO",
            ("orders.create", "orders.view", "order_items.manage", "order_items.deliver"),
            ("orders.cancel", "order_items.update_kitchen_status", "order_items.cancel_in_progress"),
        ),
        (
            "GARZON",
            ("orders.create", "orders.view", "order_items.manage", "order_items.deliver"),
            ("orders.cancel", "order_items.update_kitchen_status", "order_items.cancel_in_progress"),
        ),
        (
            "COCINA",
            ("orders.view", "order_items.update_kitchen_status"),
            (
                "orders.create",
                "orders.cancel",
                "order_items.manage",
                "order_items.deliver",
                "order_items.cancel_in_progress",
            ),
        ),
        ("BODEGA", (), ORDERS_PERMISSION_CODES),
    ],
)
def test_preset_por_rol_coincide_con_g(
    role_code: str, expected_present: tuple[str, ...], expected_absent: tuple[str, ...]
) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    for code in expected_present:
        assert code in preset
    for code in expected_absent:
        assert code not in preset


async def _seed_order_with_item(db_session, client, admin, location, table=None):
    payload = {
        "client_request_id": str(uuid.uuid4()),
        "location_id": str(location.id),
        "tipo": "mesa" if table is not None else "mostrador",
    }
    if table is not None:
        payload["table_id"] = str(table.id)
    response = await client.post("/api/v1/orders", json=payload, headers=auth_header_for(admin))
    return response.json()


@pytest.mark.asyncio
async def test_orders_create_positivo_garzon(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location.id), "tipo": "mostrador"},
        headers=auth_header_for(garzon),
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_orders_create_negativo_cocina(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])

    response = await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location.id), "tipo": "mostrador"},
        headers=auth_header_for(cocina),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_orders_view_positivo_cocina(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])

    response = await client.get("/api/v1/orders", headers=auth_header_for(cocina))
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_orders_view_negativo_bodega(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])

    response = await client.get("/api/v1/orders", headers=auth_header_for(bodega))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_order_items_manage_positivo_garzon_agrega_item(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from decimal import Decimal

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("1000"))
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    order = await _seed_order_with_item(db_session, client, garzon, location)
    response = await client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"},
        headers=auth_header_for(garzon),
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_order_items_manage_negativo_cocina(client: AsyncClient, db_session: AsyncSession) -> None:
    from decimal import Decimal

    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("1000"))
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])

    order = await _seed_order_with_item(db_session, client, admin, location)
    response = await client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"},
        headers=auth_header_for(cocina),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_order_items_manage_cubre_cancelar_desde_nuevo_para_garzon(
    client: AsyncClient, db_session: AsyncSession
) -> None:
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
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"}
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


@pytest.mark.asyncio
async def test_order_items_manage_negativo_cocina_no_puede_cancelar(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"}
            ],
        },
        headers=auth_header_for(admin),
    )
    order_id = order_response.json()["id"]
    item_id = order_response.json()["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order_id}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(cocina),
    )
    assert response.status_code == 403


async def _order_with_item_sent_to_kitchen(client: AsyncClient, headers: dict, location, product) -> dict:
    response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"}
            ],
        },
        headers=headers,
    )
    order = response.json()
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)
    return order


@pytest.mark.asyncio
async def test_order_items_update_kitchen_status_positivo_cocina(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]

    response = await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(cocina),
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_order_items_update_kitchen_status_negativo_garzon(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]

    response = await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(garzon),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_order_items_deliver_positivo_garzon(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=auth_header_for(garzon)
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_order_items_deliver_negativo_cocina(client: AsyncClient, db_session: AsyncSession) -> None:
    """Criterio de aceptación explícito de §K: COCINA no tiene
    order_items.deliver, ni siquiera con el ítem en LISTO."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=auth_header_for(cocina)
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_order_items_cancel_in_progress_positivo_admin(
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

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_order_items_cancel_in_progress_negativo_cajero(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(cajero),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 409),
        ("GERENTE", 409),
        ("CAJERO", 409),
        ("GARZON", 409),
        ("COCINA", 403),
    ],
)
async def test_cancelar_desde_entregado_rechazado_para_todos_los_roles(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    """Criterio de aceptación explícito de §K: cancelar desde ENTREGADO se
    rechaza para TODOS los roles, incluido ADMIN — no es una cuestión de
    permiso, es una transición inexistente en este módulo. Los roles que sí
    llegan al caso de uso (tienen order_items.manage o cancel_in_progress)
    reciben 409 (conflicto de estado, no de permiso); COCINA, que no tiene
    ninguno de los dos, sigue recibiendo 403 en la puerta de entrada de la
    ruta — nunca llega a evaluar el estado del ítem."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await _order_with_item_sent_to_kitchen(client, auth_header_for(admin), location, product)
    item_id = order["items"][0]["id"]
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=auth_header_for(admin),
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=auth_header_for(admin),
    )
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 200),
        ("GERENTE", 200),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_orders_cancel_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order_response = await client.post(
        "/api/v1/orders",
        json={"client_request_id": str(uuid.uuid4()), "location_id": str(location.id), "tipo": "mostrador"},
        headers=auth_header_for(admin),
    )
    order_id = order_response.json()["id"]

    response = await client.post(
        f"/api/v1/orders/{order_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_orders_cancel_no_esta_asignado_a_cajero_ni_garzon(db_session: AsyncSession) -> None:
    """Verificación redundante a nivel de preset (además de la verificación
    real de endpoint de arriba), documentando la matriz completa de §G."""
    company = await make_company(db_session)
    roles = await seed_company(db_session, company)

    for role_code in ("CAJERO", "GARZON", "COCINA", "BODEGA"):
        role_permissions = await _permission_codes_for_role(db_session, roles[role_code])
        assert "orders.cancel" not in role_permissions
        assert "order_items.cancel_in_progress" not in role_permissions

    for role_code in ("ADMIN", "GERENTE"):
        role_permissions = await _permission_codes_for_role(db_session, roles[role_code])
        assert "orders.cancel" in role_permissions
        assert "order_items.cancel_in_progress" in role_permissions


async def _permission_codes_for_role(db_session: AsyncSession, role: Role) -> set[str]:
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
    )
    return set((await db_session.execute(stmt)).scalars().all())
