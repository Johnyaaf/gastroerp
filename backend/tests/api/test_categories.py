"""Tests de categorías (04_MODULE_01_SPEC.md §D.6, §F, §K, §M.3)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_admin_crea_categoria(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/categories", json={"nombre": "Entradas"}, headers=auth_header_for(admin)
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Entradas"
    assert response.json()["parent_id"] is None


@pytest.mark.asyncio
async def test_gerente_puede_crear_categoria(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.post(
        "/api/v1/categories", json={"nombre": "Postres"}, headers=auth_header_for(gerente)
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_cajero_solo_puede_leer_categorias(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    read_response = await client.get("/api/v1/categories", headers=auth_header_for(cajero))
    assert read_response.status_code == 200

    write_response = await client.post(
        "/api/v1/categories", json={"nombre": "Bebidas"}, headers=auth_header_for(cajero)
    )
    assert write_response.status_code == 403


@pytest.mark.asyncio
async def test_categoria_hija_se_crea_con_parent_id(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    parent_response = await client.post(
        "/api/v1/categories", json={"nombre": "Entradas"}, headers=auth_header_for(admin)
    )
    parent_id = parent_response.json()["id"]

    child_response = await client.post(
        "/api/v1/categories",
        json={"nombre": "Frías", "parent_id": parent_id},
        headers=auth_header_for(admin),
    )
    assert child_response.status_code == 201
    assert child_response.json()["parent_id"] == parent_id


@pytest.mark.asyncio
async def test_no_permite_ciclo_directo(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    category_response = await client.post(
        "/api/v1/categories", json={"nombre": "Entradas"}, headers=auth_header_for(admin)
    )
    category_id = category_response.json()["id"]

    response = await client.patch(
        f"/api/v1/categories/{category_id}",
        json={"parent_id": category_id},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_no_permite_ciclo_indirecto(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    parent_response = await client.post(
        "/api/v1/categories", json={"nombre": "Entradas"}, headers=auth_header_for(admin)
    )
    parent_id = parent_response.json()["id"]

    child_response = await client.post(
        "/api/v1/categories",
        json={"nombre": "Frías", "parent_id": parent_id},
        headers=auth_header_for(admin),
    )
    child_id = child_response.json()["id"]

    # Intentar que "Entradas" (el padre) pase a ser hija de "Frías" (su propia hija).
    response = await client.patch(
        f"/api/v1/categories/{parent_id}",
        json={"parent_id": child_id},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_no_desactiva_categoria_con_subcategorias_activas(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    parent_response = await client.post(
        "/api/v1/categories", json={"nombre": "Entradas"}, headers=auth_header_for(admin)
    )
    parent_id = parent_response.json()["id"]
    await client.post(
        "/api/v1/categories",
        json={"nombre": "Frías", "parent_id": parent_id},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/categories/{parent_id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 422
    assert "subcategorías activas" in response.json()["detail"]


@pytest.mark.asyncio
async def test_desactiva_categoria_sin_subcategorias_activas(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    category_response = await client.post(
        "/api/v1/categories", json={"nombre": "Entradas"}, headers=auth_header_for(admin)
    )
    category_id = category_response.json()["id"]

    response = await client.post(
        f"/api/v1/categories/{category_id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False


@pytest.mark.asyncio
async def test_empresa_a_no_puede_ver_categoria_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    roles_b = await seed_company(db_session, company_b)
    admin_b, _ = await make_user(db_session, company_b, roles_b["ADMIN"], [location_b])

    category_b_response = await client.post(
        "/api/v1/categories", json={"nombre": "Categoría B"}, headers=auth_header_for(admin_b)
    )
    category_b_id = category_b_response.json()["id"]

    response = await client.get(
        f"/api/v1/categories/{category_b_id}", headers=auth_header_for(admin_a)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_no_desactiva_categoria_con_productos_activos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Completa la deuda técnica diferida en el Incremento 2 (§D.6)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    category_response = await client.post(
        "/api/v1/categories", json={"nombre": "Bebidas"}, headers=auth_header_for(admin)
    )
    category_id = category_response.json()["id"]

    await client.post(
        "/api/v1/products",
        json={
            "nombre": "Bebida",
            "sku": "BEB-CAT-001",
            "category_id": category_id,
            "precio_venta": "1500",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/categories/{category_id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 422
    assert "productos activos" in response.json()["detail"]


@pytest.mark.asyncio
async def test_desactiva_categoria_si_el_producto_ya_esta_inactivo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    category_response = await client.post(
        "/api/v1/categories", json={"nombre": "Bebidas"}, headers=auth_header_for(admin)
    )
    category_id = category_response.json()["id"]

    product_response = await client.post(
        "/api/v1/products",
        json={
            "nombre": "Bebida",
            "sku": "BEB-CAT-002",
            "category_id": category_id,
            "precio_venta": "1500",
            "requiere_preparacion": False,
        },
        headers=auth_header_for(admin),
    )
    product_id = product_response.json()["id"]
    await client.post(f"/api/v1/products/{product_id}/deactivate", headers=auth_header_for(admin))

    response = await client.post(
        f"/api/v1/categories/{category_id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
