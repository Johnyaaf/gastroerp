"""
Tests de contrato HTTP de CRUD de suppliers (12_MODULE_05_SPEC.md v1.0
§D, §H, Incremento 1). Company-scoped, mismo patrón estándar de
`tests/api/test_ingredients.py`. `rut` reutiliza el validador de dígito
verificador módulo 11 ya probado en `tests/domain/test_rut_validator.py`.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.companies.validators import compute_check_digit
from tests.conftest import (
    auth_header_for,
    make_company,
    make_location,
    make_supplier,
    make_user,
    make_valid_rut,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
async def test_admin_crea_proveedor(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)
    rut = make_valid_rut()

    response = await client.post(
        "/api/v1/suppliers",
        json={"nombre": "Distribuidora Central", "rut": rut, "condiciones_pago": "30 días"},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["nombre"] == "Distribuidora Central"
    assert body["rut"] == rut
    assert body["condiciones_pago"] == "30 días"
    assert body["company_id"] == str(company.id)
    assert body["activo"] is True


@pytest.mark.asyncio
async def test_crear_proveedor_con_rut_invalido_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/suppliers",
        json={"nombre": "Distribuidora Central", "rut": "11111111-0"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_proveedor_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/suppliers",
        json={"nombre": "", "rut": make_valid_rut()},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_editar_proveedor_cambia_nombre_y_rut(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company, nombre="Nombre Viejo")
    admin, _ = await _admin(db_session, company, location)
    number = 20_000_001
    new_rut = f"{number}-{compute_check_digit(number)}"

    response = await client.patch(
        f"/api/v1/suppliers/{supplier.id}",
        json={"nombre": "Nombre Nuevo", "rut": new_rut},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["nombre"] == "Nombre Nuevo"
    assert body["rut"] == new_rut


@pytest.mark.asyncio
async def test_editar_proveedor_con_rut_invalido_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/suppliers/{supplier.id}",
        json={"rut": "11111111-0"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_desactivar_y_reactivar_proveedor(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    deactivate_response = await client.post(
        f"/api/v1/suppliers/{supplier.id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["activo"] is False

    activate_response = await client.post(
        f"/api/v1/suppliers/{supplier.id}/activate", headers=headers
    )
    assert activate_response.status_code == 200
    assert activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_listar_proveedores_de_la_empresa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    await make_supplier(db_session, company, nombre="Proveedor A")
    await make_supplier(db_session, company, nombre="Proveedor B")
    admin, _ = await _admin(db_session, company, location)

    response = await client.get("/api/v1/suppliers", headers=auth_header_for(admin))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {s["nombre"] for s in body["items"]} == {"Proveedor A", "Proveedor B"}


@pytest.mark.asyncio
async def test_empresa_a_no_ve_proveedores_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    await make_supplier(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get("/api/v1/suppliers", headers=auth_header_for(admin_b))
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_editar_proveedor_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    supplier_a = await make_supplier(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.patch(
        f"/api/v1/suppliers/{supplier_a.id}",
        json={"nombre": "Hackeado"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_editar_proveedor_inexistente_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/suppliers/{uuid.uuid4()}",
        json={"nombre": "No existe"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 404
