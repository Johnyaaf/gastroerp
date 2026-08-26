"""
Tests de contrato HTTP de CRUD de cash_registers (08_MODULE_03_CAJA_SPEC.md
v1.2 §H, §G — fix de gap real post-Incremento 1). Mismo patrón estándar de
`tests/api/test_tables.py`/`test_kitchen_stations.py`.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_cash_register,
    make_company,
    make_location,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
async def test_admin_crea_caja(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location.id), "nombre": "Caja Principal"},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["nombre"] == "Caja Principal"
    assert body["location_id"] == str(location.id)
    assert body["activo"] is True


@pytest.mark.asyncio
async def test_crear_caja_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location.id), "nombre": ""},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_caja_en_local_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location_a.id), "nombre": "Caja Ajena"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_editar_caja_cambia_el_nombre(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location, nombre="Caja Vieja")
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/cash-registers/{register.id}",
        json={"nombre": "Caja Nueva"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    assert response.json()["nombre"] == "Caja Nueva"


@pytest.mark.asyncio
async def test_editar_caja_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/cash-registers/{register.id}",
        json={"nombre": ""},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_desactivar_y_reactivar_caja(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    deactivate_response = await client.post(
        f"/api/v1/cash-registers/{register.id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["activo"] is False

    activate_response = await client.post(
        f"/api/v1/cash-registers/{register.id}/activate", headers=headers
    )
    assert activate_response.status_code == 200
    assert activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_desactivar_caja_con_turno_abierto_da_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """§F.1b (v1.3): no se puede desactivar una caja con un turno abierto."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )

    response = await client.post(f"/api/v1/cash-registers/{register.id}/deactivate", headers=headers)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_abrir_turno_en_caja_recien_creada_de_punta_a_punta(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Criterio explícito del prompt: con el CRUD de cash_registers ya se
    puede crear una caja real y abrir un turno sobre ella sin tocar la base
    de datos directamente."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    create_response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location.id), "nombre": "Caja Principal"},
        headers=headers,
    )
    register_id = create_response.json()["id"]

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": register_id, "fondo_inicial": "20000"},
        headers=headers,
    )
    assert open_response.status_code == 201
    assert open_response.json()["estado"] == "abierta"


@pytest.mark.asyncio
async def test_listar_cajas_se_filtra_a_los_locales_autorizados_del_usuario(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    await make_cash_register(db_session, company, location_autorizado, nombre="Caja Autorizada")
    await make_cash_register(db_session, company, location_ajeno, nombre="Caja Ajena")

    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.get("/api/v1/cash-registers", headers=auth_header_for(gerente))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["nombre"] == "Caja Autorizada"


@pytest.mark.asyncio
async def test_admin_lista_cajas_de_todos_los_locales_sin_restriccion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    await make_cash_register(db_session, company, location_1)
    await make_cash_register(db_session, company, location_2)
    admin, _ = await _admin(db_session, company, location_1)

    response = await client.get("/api/v1/cash-registers", headers=auth_header_for(admin))
    assert response.status_code == 200
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_gerente_no_puede_crear_caja_en_local_fuera_de_su_alcance(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.post(
        "/api/v1/cash-registers",
        json={"location_id": str(location_ajeno.id), "nombre": "Caja Ajena"},
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_empresa_a_no_ve_cajas_de_empresa_b(client: AsyncClient, db_session: AsyncSession) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    await make_cash_register(db_session, company_a, location_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get("/api/v1/cash-registers", headers=auth_header_for(admin_b))
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_editar_caja_de_otra_empresa_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    register_a = await make_cash_register(db_session, company_a, location_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.patch(
        f"/api/v1/cash-registers/{register_a.id}",
        json={"nombre": "Hackeada"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_editar_caja_inexistente_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/cash-registers/{uuid.uuid4()}",
        json={"nombre": "No existe"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 404
