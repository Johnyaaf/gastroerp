"""
Tests de RBAC de pagos, cierre de orden y anulación de pago
(08_MODULE_03_CAJA_SPEC.md §G, §L "Permisos"): `payments.create`,
`orders.close`, y la distinción exacta entre `payments.void`
(GERENTE/ADMIN, orden todavía `servida`) y `payments.void_after_close`
(exclusivo ADMIN, orden ya `cerrada`) — dos permisos distintos, no uno con
dos niveles de chequeo informal.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_cash_register,
    make_category,
    make_company,
    make_location,
    make_payment_method,
    make_product,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


async def _servida_order_with_open_session(client, db_session, admin_headers, location, product, register):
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
        headers=admin_headers,
    )
    order = order_response.json()
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=admin_headers)
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=admin_headers,
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=admin_headers,
    )
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=admin_headers)

    session_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=admin_headers,
    )
    return order["id"], session_response.json()["id"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 201), ("GERENTE", 201), ("CAJERO", 201), ("GARZON", 201), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_payments_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    order_id, cash_session_id = await _servida_order_with_open_session(
        client, db_session, auth_header_for(admin), location, product, register
    )

    response = await client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": "10000",
        },
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 200), ("GARZON", 200), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_orders_close_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])
    admin_headers = auth_header_for(admin)

    order_id, cash_session_id = await _servida_order_with_open_session(
        client, db_session, admin_headers, location, product, register
    )
    await client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": "10000",
        },
        headers=admin_headers,
    )

    response = await client.post(f"/api/v1/orders/{order_id}/close", headers=auth_header_for(actor_user))
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 201), ("GERENTE", 201), ("CAJERO", 201), ("GARZON", 201), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_payments_create_con_propina_mismos_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    """§F.4b: la propina viaja en la misma request de creación de pago — no
    hay un permiso separado, `payments.create` sigue siendo el único chequeo."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    order_id, cash_session_id = await _servida_order_with_open_session(
        client, db_session, auth_header_for(admin), location, product, register
    )

    response = await client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": "10000",
            "propina": "500",
        },
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


async def _get_first_cancellation_reason_id(client: AsyncClient, headers: dict) -> str:
    response = await client.get("/api/v1/cancellation-reasons", headers=headers)
    return response.json()[0]["id"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 403), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_payments_void_orden_servida_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    """§K: GERENTE anula un pago de una orden todavía SERVIDA -> aceptado
    (payments.void alcanza, no hace falta escalar a ADMIN)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])
    admin_headers = auth_header_for(admin)

    order_id, cash_session_id = await _servida_order_with_open_session(
        client, db_session, admin_headers, location, product, register
    )
    payment_response = await client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": "4000",
        },
        headers=admin_headers,
    )
    payment_id = payment_response.json()["id"]
    reason_id = await _get_first_cancellation_reason_id(client, admin_headers)

    response = await client.post(
        f"/api/v1/orders/{order_id}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 403), ("CAJERO", 403), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_payments_void_orden_cerrada_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    """§K: GERENTE NO puede anular un pago de una orden ya CERRADA (exige
    payments.void_after_close, exclusivo ADMIN) — la distinción exacta
    entre los dos permisos, verificada por rol."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])
    admin_headers = auth_header_for(admin)

    order_id, cash_session_id = await _servida_order_with_open_session(
        client, db_session, admin_headers, location, product, register
    )
    payment_response = await client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": "10000",
        },
        headers=admin_headers,
    )
    payment_id = payment_response.json()["id"]
    await client.post(f"/api/v1/orders/{order_id}/close", headers=admin_headers)
    reason_id = await _get_first_cancellation_reason_id(client, admin_headers)

    response = await client.post(
        f"/api/v1/orders/{order_id}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_payments_void_no_esta_asignado_a_cajero_ni_garzon(db_session: AsyncSession) -> None:
    """Verificación redundante a nivel de preset (además de la verificación
    real de endpoint de arriba) — mismo criterio que
    `test_orders_permissions.py::test_orders_cancel_no_esta_asignado_a_cajero_ni_garzon`."""
    from sqlalchemy import select

    from gastroerp.domain.permissions.models import Permission, RolePermission
    from gastroerp.domain.roles.models import Role

    async def _permission_codes_for_role(role: Role) -> set[str]:
        stmt = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role.id)
        )
        return set((await db_session.execute(stmt)).scalars().all())

    company = await make_company(db_session)
    roles = await seed_company(db_session, company)

    for role_code in ("CAJERO", "GARZON", "COCINA", "BODEGA"):
        role_permissions = await _permission_codes_for_role(roles[role_code])
        assert "payments.void" not in role_permissions
        assert "payments.void_after_close" not in role_permissions

    gerente_permissions = await _permission_codes_for_role(roles["GERENTE"])
    assert "payments.void" in gerente_permissions
    assert "payments.void_after_close" not in gerente_permissions

    admin_permissions = await _permission_codes_for_role(roles["ADMIN"])
    assert "payments.void" in admin_permissions
    assert "payments.void_after_close" in admin_permissions
