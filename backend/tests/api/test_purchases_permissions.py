"""
Tests de RBAC de purchases (12_MODULE_05_SPEC.md v1.1 §G, Incremento 2):
`purchases.view`/`.manage` ya estaban sembrados desde el Incremento 1 —
este incremento es su primer caso de uso real. Mismo preset ya cerrado:
ADMIN/GERENTE/BODEGA los 7 códigos de Compras, CAJERO/GARZÓN/COCINA
ninguno.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_location,
    make_purchase,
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
