"""
Tests de RBAC del CRUD de suppliers (12_MODULE_05_SPEC.md v1.0 §G,
Incremento 1). Preset ya cerrado en la spec: ADMIN/GERENTE/BODEGA los 7
códigos de Compras/Proveedores, CAJERO/GARZÓN/COCINA ninguno, ni siquiera
`.view` — mismo default restrictivo que `inventory.view` en Módulo 04.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import (
    auth_header_for,
    make_company,
    make_location,
    make_supplier,
    make_user,
    make_valid_rut,
    seed_company,
)

PURCHASING_PERMISSION_CODES = (
    "suppliers.view",
    "suppliers.manage",
    "purchase_orders.view",
    "purchase_orders.manage",
    "purchases.view",
    "purchases.manage",
    "purchases.return",
)


def test_los_7_codigos_estan_en_el_catalogo() -> None:
    for code in PURCHASING_PERMISSION_CODES:
        assert code in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", PURCHASING_PERMISSION_CODES, ()),
        ("GERENTE", PURCHASING_PERMISSION_CODES, ()),
        ("BODEGA", PURCHASING_PERMISSION_CODES, ()),
        ("CAJERO", (), PURCHASING_PERMISSION_CODES),
        ("GARZON", (), PURCHASING_PERMISSION_CODES),
        ("COCINA", (), PURCHASING_PERMISSION_CODES),
    ],
)
def test_preset_de_compras_por_rol(
    role_code: str, expected_present: tuple[str, ...], expected_absent: tuple[str, ...]
) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    for code in expected_present:
        assert code in preset, f"{code} debería estar en el preset de {role_code}"
    for code in expected_absent:
        assert code not in preset, f"{code} NO debería estar en el preset de {role_code}"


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
async def test_suppliers_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.get("/api/v1/suppliers", headers=auth_header_for(actor_user))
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
async def test_suppliers_manage_create_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/suppliers",
        json={"nombre": "Distribuidora Test", "rut": make_valid_rut()},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
async def test_cajero_no_ve_ni_gestiona_proveedores_ni_siquiera_view(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Confirmación explícita del default restrictivo (§G): a diferencia de
    ingredients/recipes (donde CAJERO SÍ tiene `.view`), acá no tiene NADA."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_supplier(db_session, company)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])
    headers = auth_header_for(cajero)

    view_response = await client.get("/api/v1/suppliers", headers=headers)
    assert view_response.status_code == 403

    create_response = await client.post(
        "/api/v1/suppliers",
        json={"nombre": "Distribuidora Test", "rut": make_valid_rut()},
        headers=headers,
    )
    assert create_response.status_code == 403


@pytest.mark.asyncio
async def test_bodega_puede_crear_y_gestionar_proveedores(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])
    headers = auth_header_for(bodega)

    create_response = await client.post(
        "/api/v1/suppliers",
        json={"nombre": "Distribuidora Test", "rut": make_valid_rut()},
        headers=headers,
    )
    assert create_response.status_code == 201
    supplier_id = create_response.json()["id"]

    deactivate_response = await client.post(
        f"/api/v1/suppliers/{supplier_id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
