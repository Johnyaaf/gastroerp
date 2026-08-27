"""
Tests de contrato HTTP de CRUD de ingredients (10_MODULE_04_SPEC.md §D, §H,
Incremento 1). Location-scoped (company_id + location_id explícitos) —
mismo patrón estándar de `tests/api/test_cash_registers.py`.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_location,
    make_unit_of_measure,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
async def test_admin_crea_ingrediente(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company, nombre="kg")
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location.id),
            "nombre": "Tomate",
            "unit_of_measure_id": str(unit.id),
            "stock_minimo": "5",
        },
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["nombre"] == "Tomate"
    assert body["location_id"] == str(location.id)
    assert body["unit_of_measure_id"] == str(unit.id)
    assert Decimal(body["stock_minimo"]) == Decimal("5")
    assert body["activo"] is True


@pytest.mark.asyncio
async def test_crear_ingrediente_stock_actual_y_costo_siempre_nacen_en_cero(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """§D: `stock_actual`/`costo_promedio_ponderado` no son parte de este
    CRUD — se ignora cualquier intento de mandarlos en el body, siempre
    nacen en 0 (se actualizan recién con el mecanismo real de movimientos
    de inventario, Incremento 3)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location.id),
            "nombre": "Tomate",
            "unit_of_measure_id": str(unit.id),
            "stock_actual": "999",
            "costo_promedio_ponderado": "50",
        },
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert Decimal(body["stock_actual"]) == Decimal("0")
    assert Decimal(body["costo_promedio_ponderado"]) == Decimal("0")


@pytest.mark.asyncio
async def test_crear_ingrediente_con_nombre_vacio_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/ingredients",
        json={"location_id": str(location.id), "nombre": "", "unit_of_measure_id": str(unit.id)},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_ingrediente_con_stock_minimo_negativo_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location.id),
            "nombre": "Tomate",
            "unit_of_measure_id": str(unit.id),
            "stock_minimo": "-1",
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_ingrediente_con_unidad_de_medida_de_otra_empresa_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    admin_a, _ = await _admin(db_session, company_a, location_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    unit_b = await make_unit_of_measure(db_session, company_b)

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location_a.id),
            "nombre": "Tomate",
            "unit_of_measure_id": str(unit_b.id),
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_ingrediente_en_local_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    unit_b = await make_unit_of_measure(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location_a.id),
            "nombre": "Ajeno",
            "unit_of_measure_id": str(unit_b.id),
        },
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_editar_ingrediente_cambia_nombre_y_stock_minimo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location, unit, nombre="Tomate Viejo")
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/ingredients/{ingredient.id}",
        json={"nombre": "Tomate Nuevo", "stock_minimo": "10"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["nombre"] == "Tomate Nuevo"
    assert Decimal(body["stock_minimo"]) == Decimal("10")


@pytest.mark.asyncio
async def test_desactivar_y_reactivar_ingrediente(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location, unit)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    deactivate_response = await client.post(
        f"/api/v1/ingredients/{ingredient.id}/deactivate", headers=headers
    )
    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["activo"] is False

    activate_response = await client.post(
        f"/api/v1/ingredients/{ingredient.id}/activate", headers=headers
    )
    assert activate_response.status_code == 200
    assert activate_response.json()["activo"] is True


@pytest.mark.asyncio
async def test_listar_ingredientes_se_filtra_a_los_locales_autorizados_del_usuario(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    unit = await make_unit_of_measure(db_session, company)
    await make_ingredient(db_session, company, location_autorizado, unit, nombre="Autorizado")
    await make_ingredient(db_session, company, location_ajeno, unit, nombre="Ajeno")

    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.get("/api/v1/ingredients", headers=auth_header_for(gerente))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["nombre"] == "Autorizado"


@pytest.mark.asyncio
async def test_admin_lista_ingredientes_de_todos_los_locales_sin_restriccion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_1 = await make_location(db_session, company, nombre="Local 1")
    location_2 = await make_location(db_session, company, nombre="Local 2")
    unit = await make_unit_of_measure(db_session, company)
    await make_ingredient(db_session, company, location_1, unit)
    await make_ingredient(db_session, company, location_2, unit)
    admin, _ = await _admin(db_session, company, location_1)

    response = await client.get("/api/v1/ingredients", headers=auth_header_for(admin))
    assert response.status_code == 200
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_gerente_no_puede_crear_ingrediente_en_local_fuera_de_su_alcance(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    unit = await make_unit_of_measure(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.post(
        "/api/v1/ingredients",
        json={
            "location_id": str(location_ajeno.id),
            "nombre": "Ajeno",
            "unit_of_measure_id": str(unit.id),
        },
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_empresa_a_no_ve_ingredientes_de_empresa_b(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    unit_a = await make_unit_of_measure(db_session, company_a)
    await make_ingredient(db_session, company_a, location_a, unit_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get("/api/v1/ingredients", headers=auth_header_for(admin_b))
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_editar_ingrediente_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    unit_a = await make_unit_of_measure(db_session, company_a)
    ingredient_a = await make_ingredient(db_session, company_a, location_a, unit_a)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.patch(
        f"/api/v1/ingredients/{ingredient_a.id}",
        json={"nombre": "Hackeado"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_ver_ingrediente_de_local_fuera_de_alcance_da_403(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location_ajeno, unit)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.get(
        f"/api/v1/ingredients/{ingredient.id}", headers=auth_header_for(gerente)
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_editar_ingrediente_inexistente_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin, _ = await _admin(db_session, company, location)

    response = await client.patch(
        f"/api/v1/ingredients/{uuid.uuid4()}",
        json={"nombre": "No existe"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 404
