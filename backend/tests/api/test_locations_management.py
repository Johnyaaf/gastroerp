"""
Tests de CRUD de locales (04_MODULE_01_SPEC.md §D.3, §F.2). Separado de
tests/api/test_locations.py (que cubre el aislamiento por user_locations del
Incremento 1) para no mezclar ambas responsabilidades.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_admin_crea_local(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/locations", json={"nombre": "Local Nuevo"}, headers=auth_header_for(admin)
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Local Nuevo"


@pytest.mark.asyncio
async def test_nombre_duplicado_en_misma_empresa_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company, nombre="Local Centro")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/locations", json={"nombre": "Local Centro"}, headers=auth_header_for(admin)
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_gerente_no_puede_crear_local(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.post(
        "/api/v1/locations", json={"nombre": "Otro Local"}, headers=auth_header_for(gerente)
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_gerente_puede_leer_locales(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.get("/api/v1/locations", headers=auth_header_for(gerente))
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_cajero_no_tiene_acceso_a_locales(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    response = await client.get("/api/v1/locations", headers=auth_header_for(cajero))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_no_se_puede_desactivar_el_unico_local_activo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        f"/api/v1/locations/{location.id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 422
    assert "al menos un local activo" in response.json()["detail"]


@pytest.mark.asyncio
async def test_se_puede_desactivar_local_si_queda_otro_activo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_1, location_2])

    response = await client.post(
        f"/api/v1/locations/{location_1.id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False


@pytest.mark.asyncio
async def test_filtro_activo_true_solo_devuelve_locales_activos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_activo = await make_location(db_session, company, nombre="Local Activo")
    location_a_desactivar = await make_location(db_session, company, nombre="Local A Desactivar")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_activo])
    await client.post(
        f"/api/v1/locations/{location_a_desactivar.id}/deactivate", headers=auth_header_for(admin)
    )

    response = await client.get("/api/v1/locations?activo=true", headers=auth_header_for(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert [item["nombre"] for item in body["items"]] == ["Local Activo"]


@pytest.mark.asyncio
async def test_filtro_activo_false_solo_devuelve_locales_inactivos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_activo = await make_location(db_session, company, nombre="Local Activo")
    location_a_desactivar = await make_location(db_session, company, nombre="Local A Desactivar")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_activo])
    await client.post(
        f"/api/v1/locations/{location_a_desactivar.id}/deactivate", headers=auth_header_for(admin)
    )

    response = await client.get("/api/v1/locations?activo=false", headers=auth_header_for(admin))

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert [item["nombre"] for item in body["items"]] == ["Local A Desactivar"]


@pytest.mark.asyncio
async def test_sin_filtro_activo_devuelve_todos_los_locales(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_activo = await make_location(db_session, company, nombre="Local Activo")
    location_a_desactivar = await make_location(db_session, company, nombre="Local A Desactivar")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location_activo])
    await client.post(
        f"/api/v1/locations/{location_a_desactivar.id}/deactivate", headers=auth_header_for(admin)
    )

    response = await client.get("/api/v1/locations", headers=auth_header_for(admin))

    assert response.status_code == 200
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_empresa_a_no_puede_ver_local_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)

    response = await client.get(
        f"/api/v1/locations/{location_b.id}", headers=auth_header_for(admin_a)
    )
    assert response.status_code == 404
