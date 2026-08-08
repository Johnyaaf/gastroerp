"""Tests de productos (04_MODULE_01_SPEC.md §D.7, §F, §K)."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.audit.models import AuditLog
from tests.conftest import (
    auth_header_for,
    make_category,
    make_company,
    make_kitchen_station,
    make_location,
    make_user,
    seed_company,
)


@pytest.mark.asyncio
async def test_admin_crea_producto_con_estacion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    station = await make_kitchen_station(db_session, location)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Hamburguesa",
            "sku": "HAMB-001",
            "category_id": str(category.id),
            "precio_venta": "5990",
            "kitchen_station_id": str(station.id),
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["activo"] is True
    assert body["disponible"] is True


@pytest.mark.asyncio
async def test_producto_sin_estacion_requiere_no_requiere_preparacion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    rejected = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Bebida",
            "sku": "BEB-001",
            "category_id": str(category.id),
            "precio_venta": "1500",
        },
        headers=auth_header_for(admin),
    )
    assert rejected.status_code == 422

    accepted = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Bebida",
            "sku": "BEB-001",
            "category_id": str(category.id),
            "precio_venta": "1500",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )
    assert accepted.status_code == 201


@pytest.mark.asyncio
async def test_sku_duplicado_en_misma_empresa_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    payload = {
        "nombre": "Bebida",
        "sku": "BEB-001",
        "category_id": str(category.id),
        "precio_venta": "1500",
        "requiere_preparacion": False,
    }
    first = await client.post("/api/v1/products", json=payload, headers=auth_header_for(admin))
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/products",
        json={**payload, "nombre": "Otra bebida"},
        headers=auth_header_for(admin),
    )
    assert second.status_code == 422
    assert "SKU ya existe" in second.json()["detail"]


@pytest.mark.asyncio
async def test_precio_cero_es_rechazado(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Gratis",
            "sku": "FREE-001",
            "category_id": str(category.id),
            "precio_venta": "0",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_categoria_de_otra_empresa_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    category_b = await make_category(db_session, company_b)

    response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Intruso",
            "sku": "INT-001",
            "category_id": str(category_b.id),
            "precio_venta": "1000",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_cajero_solo_puede_leer_productos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    read_response = await client.get("/api/v1/products", headers=auth_header_for(cajero))
    assert read_response.status_code == 200

    write_response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Papas",
            "sku": "PAP-001",
            "category_id": str(category.id),
            "precio_venta": "2000",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(cajero),
    )
    assert write_response.status_code == 403


@pytest.mark.asyncio
async def test_activar_y_desactivar_producto(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Papas",
            "sku": "PAP-001",
            "category_id": str(category.id),
            "precio_venta": "2000",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )
    product_id = create_response.json()["id"]

    deactivate_response = await client.post(
        f"/api/v1/products/{product_id}/deactivate", headers=auth_header_for(admin)
    )
    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["activo"] is False

    activate_response = await client.post(
        f"/api/v1/products/{product_id}/activate", headers=auth_header_for(admin)
    )
    assert activate_response.status_code == 200
    assert activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_toggle_disponibilidad_no_genera_auditoria(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Papas",
            "sku": "PAP-001",
            "category_id": str(category.id),
            "precio_venta": "2000",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )
    product_id = uuid.UUID(create_response.json()["id"])

    count_before = (
        await db_session.execute(select(AuditLog).where(AuditLog.entidad_id == product_id))
    ).scalars().all()

    toggle_response = await client.post(
        f"/api/v1/products/{product_id}/toggle-availability", headers=auth_header_for(admin)
    )
    assert toggle_response.status_code == 200
    assert toggle_response.json()["disponible"] is False

    count_after = (
        await db_session.execute(select(AuditLog).where(AuditLog.entidad_id == product_id))
    ).scalars().all()

    assert len(count_after) == len(count_before)
