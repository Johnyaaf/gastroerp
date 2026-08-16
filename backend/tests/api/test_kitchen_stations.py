"""Tests de estaciones de cocina (04_MODULE_01_SPEC.md §D.11)."""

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
async def test_gerente_crea_estacion(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Cocina Caliente"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 201
    assert response.json()["activo"] is True


@pytest.mark.asyncio
async def test_bodega_solo_puede_leer_estaciones(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])

    read_response = await client.get("/api/v1/kitchen-stations", headers=auth_header_for(bodega))
    assert read_response.status_code == 200

    write_response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Barra"},
        headers=auth_header_for(bodega),
    )
    assert write_response.status_code == 403


@pytest.mark.asyncio
async def test_editar_estacion_toggle_activo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Despacho"},
        headers=auth_header_for(admin),
    )
    station_id = create_response.json()["id"]

    response = await client.patch(
        f"/api/v1/kitchen-stations/{station_id}",
        json={"activo": False},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False


@pytest.mark.asyncio
async def test_gerente_no_puede_crear_estacion_en_local_fuera_de_su_alcance(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Aislamiento por local (02_ARCHITECTURE.md 'Aislamiento por local vía
    user_locations'): corregido aquí como deuda técnica — antes solo se
    validaba `company_id`, mismo criterio ya aplicado en `locations` y en
    `orders`."""
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location_ajeno.id), "nombre": "Barra"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_gerente_no_puede_editar_estacion_de_local_fuera_de_su_alcance(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_ajeno])
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    create_response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location_ajeno.id), "nombre": "Barra"},
        headers=auth_header_for(admin),
    )
    station_id = create_response.json()["id"]

    response = await client.patch(
        f"/api/v1/kitchen-stations/{station_id}",
        json={"nombre": "Barra Renombrada"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_listar_estaciones_se_filtra_a_los_locales_autorizados_del_usuario(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(
        db_session, company, roles["ADMIN"], [location_autorizado, location_ajeno]
    )
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location_autorizado.id), "nombre": "Cocina"},
        headers=auth_header_for(admin),
    )
    await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location_ajeno.id), "nombre": "Barra"},
        headers=auth_header_for(admin),
    )

    response = await client.get("/api/v1/kitchen-stations", headers=auth_header_for(gerente))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["location_id"] == str(location_autorizado.id)


@pytest.mark.asyncio
async def test_admin_lista_estaciones_de_todos_los_locales_sin_restriccion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1])

    await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location_1.id), "nombre": "Cocina"},
        headers=auth_header_for(admin),
    )
    await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location_2.id), "nombre": "Barra"},
        headers=auth_header_for(admin),
    )

    response = await client.get("/api/v1/kitchen-stations", headers=auth_header_for(admin))
    assert response.status_code == 200
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_no_desactiva_estacion_con_productos_activos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Completa la deuda técnica diferida en el Incremento 2 (§D.11)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    station_response = await client.post(
        "/api/v1/kitchen-stations",
        json={"location_id": str(location.id), "nombre": "Parrilla"},
        headers=auth_header_for(admin),
    )
    station_id = station_response.json()["id"]

    await client.post(
        "/api/v1/products",
        json={
            "nombre": "Asado",
            "sku": "ASA-001",
            "category_id": str(category.id),
            "precio_venta": "8000",
            "kitchen_station_id": station_id,
        },
        headers=auth_header_for(admin),
    )

    response = await client.patch(
        f"/api/v1/kitchen-stations/{station_id}",
        json={"activo": False},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422
    assert "productos activos" in response.json()["detail"]
