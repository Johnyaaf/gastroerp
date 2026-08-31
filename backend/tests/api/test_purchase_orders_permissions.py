"""
Tests de RBAC de purchase_orders (12_MODULE_05_SPEC.md v1.0 §G,
Incremento 1). Mismo preset ya cerrado que suppliers: ADMIN/GERENTE/BODEGA
los 7 códigos de Compras, CAJERO/GARZÓN/COCINA ninguno.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_location,
    make_purchase_order,
    make_supplier,
    make_unit_of_measure,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 200),
        ("GERENTE", 200),
        ("BODEGA", 200),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_purchase_orders_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    await make_purchase_order(db_session, company, location, supplier, admin.id)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/purchase-orders", headers=auth_header_for(actor_user))
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 201),
        ("GERENTE", 201),
        ("BODEGA", 201),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_purchase_orders_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
        },
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 200),
        ("GERENTE", 200),
        ("BODEGA", 200),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_purchase_orders_manage_send_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/send", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 200),
        ("GERENTE", 200),
        ("BODEGA", 200),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_purchase_orders_manage_cancel_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/cancel", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_cocina_no_ve_ni_gestiona_ordenes_de_compra_ni_siquiera_view(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    await make_ingredient(db_session, company, unit)
    roles = await seed_company(db_session, company)
    cocina, _ = await make_user(db_session, company, roles["COCINA"], [location])
    headers = auth_header_for(cocina)

    view_response = await client.get("/api/v1/purchase-orders", headers=headers)
    assert view_response.status_code == 403

    create_response = await client.post(
        "/api/v1/purchase-orders",
        json={"location_id": str(location.id), "supplier_id": str(supplier.id), "fecha": "2026-08-31"},
        headers=headers,
    )
    assert create_response.status_code == 403


@pytest.mark.asyncio
async def test_bodega_puede_crear_enviar_y_cancelar_ordenes_de_compra(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Caso explícito de la decisión confirmada: BODEGA administra el ciclo
    completo de compras, mismo criterio que Inventario en Módulo 04."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])
    headers = auth_header_for(bodega)

    create_response = await client.post(
        "/api/v1/purchase-orders",
        json={"location_id": str(location.id), "supplier_id": str(supplier.id), "fecha": "2026-08-31"},
        headers=headers,
    )
    assert create_response.status_code == 201
    order_id = create_response.json()["id"]

    send_response = await client.post(f"/api/v1/purchase-orders/{order_id}/send", headers=headers)
    assert send_response.status_code == 200
    assert send_response.json()["estado"] == "enviada"

    cancel_response = await client.post(f"/api/v1/purchase-orders/{order_id}/cancel", headers=headers)
    assert cancel_response.status_code == 200
    assert cancel_response.json()["estado"] == "cancelada"
