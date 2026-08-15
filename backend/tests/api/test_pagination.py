"""
Tests del contrato de paginación server-side (05_FRONTEND_MODULE_01_SPEC.md
§10): todo endpoint de listado del Módulo 01 responde `{"items": [...],
"total": N}` con `limit`/`offset`, límite por defecto 50.

Se prueba en profundidad sobre `categories` y `users` (representativos: uno
sin scoping adicional, otro con el join/filtro de GERENTE), y se verifica el
sobre (`items`/`total`) en el resto de los endpoints paginados para no
duplicar la misma prueba doce veces.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_category,
    make_company,
    make_location,
    make_user,
    seed_company,
)


@pytest.mark.asyncio
async def test_categorias_respeta_limit_y_offset(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    for i in range(5):
        await client.post(
            "/api/v1/categories", json={"nombre": f"Categoría {i}"}, headers=auth_header_for(admin)
        )

    first_page = await client.get(
        "/api/v1/categories?limit=2&offset=0", headers=auth_header_for(admin)
    )
    assert first_page.status_code == 200
    body = first_page.json()
    assert body["total"] == 5
    assert len(body["items"]) == 2

    second_page = await client.get(
        "/api/v1/categories?limit=2&offset=2", headers=auth_header_for(admin)
    )
    assert len(second_page.json()["items"]) == 2

    last_page = await client.get(
        "/api/v1/categories?limit=2&offset=4", headers=auth_header_for(admin)
    )
    assert len(last_page.json()["items"]) == 1
    assert last_page.json()["total"] == 5

    # Las tres páginas no se superponen entre sí.
    ids_page_1 = {item["id"] for item in first_page.json()["items"]}
    ids_page_2 = {item["id"] for item in second_page.json()["items"]}
    ids_page_3 = {item["id"] for item in last_page.json()["items"]}
    assert ids_page_1.isdisjoint(ids_page_2)
    assert ids_page_2.isdisjoint(ids_page_3)


@pytest.mark.asyncio
async def test_categorias_limit_por_defecto_no_trunca_por_debajo_del_total(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Con menos de 50 filas, no pasar `limit` debe devolver todas igual."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    for i in range(3):
        await client.post(
            "/api/v1/categories", json={"nombre": f"Categoría {i}"}, headers=auth_header_for(admin)
        )

    response = await client.get("/api/v1/categories", headers=auth_header_for(admin))

    assert response.json()["total"] == 3
    assert len(response.json()["items"]) == 3


@pytest.mark.asyncio
async def test_categorias_limit_fuera_de_rango_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    too_high = await client.get("/api/v1/categories?limit=500", headers=auth_header_for(admin))
    assert too_high.status_code == 422

    zero = await client.get("/api/v1/categories?limit=0", headers=auth_header_for(admin))
    assert zero.status_code == 422

    negative_offset = await client.get(
        "/api/v1/categories?offset=-1", headers=auth_header_for(admin)
    )
    assert negative_offset.status_code == 422


@pytest.mark.asyncio
async def test_usuarios_total_refleja_el_conteo_filtrado_no_solo_la_pagina(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """`total` debe contar TODOS los usuarios que matchean el filtro de
    GERENTE (sus locales), no solo los de la página actual."""
    company = await make_company(db_session)
    location_gerente = await make_location(db_session, company, nombre="Local Gerente")
    location_otro = await make_location(db_session, company, nombre="Otro Local")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_gerente])
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_gerente])

    # 3 cajeros en el local del GERENTE, 2 en un local que el GERENTE no tiene autorizado.
    for i in range(3):
        await client.post(
            "/api/v1/users",
            json={
                "nombre": f"Cajero Local Gerente {i}",
                "email": f"cajero-lg-{i}@test.com",
                "password": "clave-segura-123",
                "role_id": str(roles["CAJERO"].id),
                "location_ids": [str(location_gerente.id)],
            },
            headers=auth_header_for(admin),
        )
    for i in range(2):
        await client.post(
            "/api/v1/users",
            json={
                "nombre": f"Cajero Otro Local {i}",
                "email": f"cajero-ol-{i}@test.com",
                "password": "clave-segura-123",
                "role_id": str(roles["CAJERO"].id),
                "location_ids": [str(location_otro.id)],
            },
            headers=auth_header_for(admin),
        )

    response = await client.get(
        "/api/v1/users?limit=2&offset=0", headers=auth_header_for(gerente)
    )

    assert response.status_code == 200
    body = response.json()
    # ADMIN + GERENTE + 3 cajeros de su local = 5 usuarios visibles
    # (ADMIN también tiene asignado ese mismo local), nunca los 2 del otro local.
    assert body["total"] == 5
    assert len(body["items"]) == 2


@pytest.mark.asyncio
async def test_usuarios_admin_ve_el_total_de_toda_la_empresa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    await make_user(db_session, company, roles["CAJERO"], [location])
    await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.get("/api/v1/users", headers=auth_header_for(admin))

    assert response.json()["total"] == 3


@pytest.mark.asyncio
async def test_categorias_de_otra_empresa_no_cuentan_en_el_total(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])
    await make_category(db_session, company_a, nombre="Categoría A")

    company_b = await make_company(db_session, razon_social="Empresa B")
    for i in range(4):
        await make_category(db_session, company_b, nombre=f"Categoría B{i}")

    response = await client.get("/api/v1/categories", headers=auth_header_for(admin_a))

    assert response.json()["total"] == 1


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/locations",
        "/api/v1/users",
        "/api/v1/categories",
        "/api/v1/products",
        "/api/v1/modifier-groups",
        "/api/v1/tables",
        "/api/v1/kitchen-stations",
        "/api/v1/payment-methods",
        "/api/v1/pos-terminals",
        "/api/v1/roles",
    ],
)
@pytest.mark.asyncio
async def test_todos_los_endpoints_de_listado_devuelven_el_sobre_items_total(
    path: str, client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.get(path, headers=auth_header_for(admin))

    assert response.status_code == 200
    body = response.json()
    assert "items" in body
    assert "total" in body
    assert isinstance(body["items"], list)
    assert isinstance(body["total"], int)
