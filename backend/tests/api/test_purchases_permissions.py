"""
Tests de RBAC de purchases (12_MODULE_05_SPEC.md v1.2 §G): `purchases.view`/
`.manage`/`.return` ya estaban sembrados desde el Incremento 1 — cada uno
tuvo su primer caso de uso real en un incremento distinto (`.view`/`.manage`
en el Incremento 2, `.return` acá). Mismo preset ya cerrado: ADMIN/GERENTE/
BODEGA los 7 códigos de Compras, CAJERO/GARZÓN/COCINA ninguno.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.models import Permission, RolePermission
from gastroerp.domain.roles.models import Role
from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_ingredient_stock,
    make_location,
    make_purchase,
    make_purchase_receipt_item,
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
async def test_purchases_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    await make_purchase(db_session, company, location, supplier, admin.id)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/purchases", headers=auth_header_for(actor_user))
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
async def test_purchases_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_garzon_no_ve_ni_registra_compras_ni_siquiera_view(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])
    headers = auth_header_for(garzon)

    view_response = await client.get("/api/v1/purchases", headers=headers)
    assert view_response.status_code == 403

    create_response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=headers,
    )
    assert create_response.status_code == 403


@pytest.mark.asyncio
async def test_bodega_puede_registrar_recepciones(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Caso explícito de la decisión confirmada: BODEGA administra el ciclo
    completo de compras, incluida la recepción real."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(bodega),
    )
    assert response.status_code == 201


# --------------------------------------------------------------------------
# purchases.return (Incremento 3): mismo preset de los otros 6 códigos —
# ADMIN/GERENTE/BODEGA sí, CAJERO/GARZÓN/COCINA ninguno.
# --------------------------------------------------------------------------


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
async def test_purchases_return_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    admin, roles = await _admin(db_session, company, location)
    purchase = await make_purchase(db_session, company, location, supplier, admin.id)
    receipt_item = await make_purchase_receipt_item(db_session, purchase, ingredient)
    # La devolución exige que ya exista stock de este ingrediente en este
    # local (la creó `create_purchase` al recibir, acá se arma directo
    # porque el receipt_item también se arma directo vía factory).
    await make_ingredient_stock(
        db_session, ingredient, location, stock_actual=Decimal("10"),
        costo_promedio_ponderado=Decimal("500"),
    )
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        f"/api/v1/purchases/{purchase.id}/receipt-items/{receipt_item.id}/return",
        json={"cantidad_devuelta": "1", "motivo": "Motivo"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_purchases_manage_sin_purchases_return_no_alcanza_para_devolver(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """`purchases.return` es un permiso separado a propósito (§G: "acción
    sensible, revierte stock ya recibido") — en el preset actual todos los
    roles que tienen `.manage` también tienen `.return` (ADMIN/GERENTE/
    BODEGA), así que esta distinción se prueba armando un rol custom que
    tenga `.manage` pero NO `.return`, para confirmar que el endpoint
    realmente exige el código separado y no `.manage` genérico."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    admin, roles = await _admin(db_session, company, location)
    purchase = await make_purchase(db_session, company, location, supplier, admin.id)
    receipt_item = await make_purchase_receipt_item(db_session, purchase, ingredient)

    manage_only_role = Role(
        id=uuid.uuid4(), company_id=company.id, code="SIN_DEVOLUCION",
        nombre="Comprador sin devolución", is_system=False,
    )
    db_session.add(manage_only_role)
    await db_session.flush()

    manage_permission_id = (
        await db_session.execute(select(Permission.id).where(Permission.code == "purchases.manage"))
    ).scalar_one()
    db_session.add(
        RolePermission(id=uuid.uuid4(), role_id=manage_only_role.id, permission_id=manage_permission_id)
    )
    await db_session.flush()

    actor_user, _ = await make_user(db_session, company, manage_only_role, [location])

    response = await client.post(
        f"/api/v1/purchases/{purchase.id}/receipt-items/{receipt_item.id}/return",
        json={"cantidad_devuelta": "1", "motivo": "Motivo"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == 403
