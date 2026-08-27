"""Tests de grupos de modificadores y modificadores (04_MODULE_01_SPEC.md §D.9)."""

import uuid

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


@pytest.mark.asyncio
async def test_admin_crea_grupo_multiple(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/modifier-groups",
        json={
            "nombre": "Extras",
            "tipo_seleccion": "multiple",
            "obligatorio": False,
            "min_selecciones": 0,
            "max_selecciones": 3,
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_seleccion_unica_con_max_mayor_a_1_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/modifier-groups",
        json={
            "nombre": "Punto de cocción",
            "tipo_seleccion": "unica",
            "max_selecciones": 2,
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422
    assert "selección única" in response.json()["detail"]


@pytest.mark.asyncio
async def test_minimo_mayor_a_maximo_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/modifier-groups",
        json={
            "nombre": "Extras",
            "tipo_seleccion": "multiple",
            "min_selecciones": 5,
            "max_selecciones": 2,
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_obligatorio_sin_minimo_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/modifier-groups",
        json={
            "nombre": "Extras",
            "tipo_seleccion": "multiple",
            "obligatorio": True,
            "min_selecciones": 0,
            "max_selecciones": 2,
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_editar_grupo_reevalua_reglas(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    group_id = create_response.json()["id"]

    response = await client.patch(
        f"/api/v1/modifier-groups/{group_id}",
        json={"tipo_seleccion": "unica"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_gerente_puede_crear_modificador_dentro_del_grupo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(gerente),
    )
    group_id = group_response.json()["id"]

    modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers",
        json={"nombre": "Extra queso", "precio_adicional": "500"},
        headers=auth_header_for(gerente),
    )
    assert modifier_response.status_code == 201
    assert modifier_response.json()["precio_adicional"] == "500"


@pytest.mark.asyncio
async def test_crear_modificador_con_ingredient_id_valido(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """`modifiers.ingredient_id` ahora es una FK real a `ingredients.id`
    (10_MODULE_04_SPEC.md §D, Incremento 2 de Módulo 04)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, location, unit, nombre="Queso")
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    group_id = group_response.json()["id"]

    modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers",
        json={
            "nombre": "Extra queso",
            "precio_adicional": "500",
            "ingredient_id": str(ingredient.id),
            "cantidad_ingrediente": "0.05",
        },
        headers=auth_header_for(admin),
    )
    assert modifier_response.status_code == 201
    assert modifier_response.json()["ingredient_id"] == str(ingredient.id)


@pytest.mark.asyncio
async def test_crear_modificador_con_ingredient_id_inexistente_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Antes de la FK real (Incremento 2), esto se aceptaba en silencio —
    cualquier UUID pasaba sin validación."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    group_id = group_response.json()["id"]

    modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers",
        json={"nombre": "Extra queso", "ingredient_id": str(uuid.uuid4())},
        headers=auth_header_for(admin),
    )
    assert modifier_response.status_code == 422


@pytest.mark.asyncio
async def test_editar_modificador_con_ingredient_id_de_otra_empresa_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    unit_b = await make_unit_of_measure(db_session, company_b)
    ingredient_b = await make_ingredient(db_session, company_b, location_b, unit_b)

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin_a),
    )
    group_id = group_response.json()["id"]
    modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers",
        json={"nombre": "Extra queso"},
        headers=auth_header_for(admin_a),
    )
    modifier_id = modifier_response.json()["id"]

    update_response = await client.patch(
        f"/api/v1/modifier-groups/{group_id}/modifiers/{modifier_id}",
        json={"ingredient_id": str(ingredient_b.id)},
        headers=auth_header_for(admin_a),
    )
    assert update_response.status_code == 422


@pytest.mark.asyncio
async def test_listar_modificadores_de_un_grupo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    group_id = group_response.json()["id"]

    for nombre in ["Extra queso", "Extra tocino"]:
        await client.post(
            f"/api/v1/modifier-groups/{group_id}/modifiers",
            json={"nombre": nombre},
            headers=auth_header_for(admin),
        )

    response = await client.get(
        f"/api/v1/modifier-groups/{group_id}/modifiers", headers=auth_header_for(admin)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {m["nombre"] for m in body["items"]} == {"Extra queso", "Extra tocino"}


@pytest.mark.asyncio
async def test_listar_modificadores_de_grupo_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    roles_a = await seed_company(db_session, company_a)
    admin_a, _ = await make_user(db_session, company_a, roles_a["ADMIN"], [location_a])

    company_b = await make_company(db_session, razon_social="Empresa B")
    roles_b = await seed_company(db_session, company_b)
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await make_user(db_session, company_b, roles_b["ADMIN"], [location_b])
    group_b_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras B", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin_b),
    )
    group_b_id = group_b_response.json()["id"]

    response = await client.get(
        f"/api/v1/modifier-groups/{group_b_id}/modifiers", headers=auth_header_for(admin_a)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_desactivar_grupo_y_modificador(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    group_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin),
    )
    group_id = group_response.json()["id"]
    modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers",
        json={"nombre": "Extra queso"},
        headers=auth_header_for(admin),
    )
    modifier_id = modifier_response.json()["id"]

    deactivate_modifier_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/modifiers/{modifier_id}/deactivate",
        headers=auth_header_for(admin),
    )
    assert deactivate_modifier_response.status_code == 200
    assert deactivate_modifier_response.json()["activo"] is False

    deactivate_group_response = await client.post(
        f"/api/v1/modifier-groups/{group_id}/deactivate", headers=auth_header_for(admin)
    )
    assert deactivate_group_response.status_code == 200
    assert deactivate_group_response.json()["activo"] is False


@pytest.mark.asyncio
async def test_bodega_solo_puede_leer_grupos(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    bodega, _ = await make_user(db_session, company, roles["BODEGA"], [location])

    read_response = await client.get("/api/v1/modifier-groups", headers=auth_header_for(bodega))
    assert read_response.status_code == 200

    write_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(bodega),
    )
    assert write_response.status_code == 403


@pytest.mark.asyncio
async def test_empresa_a_no_puede_ver_grupo_de_empresa_b(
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

    group_b_response = await client.post(
        "/api/v1/modifier-groups",
        json={"nombre": "Extras B", "tipo_seleccion": "multiple", "max_selecciones": 3},
        headers=auth_header_for(admin_b),
    )
    group_b_id = group_b_response.json()["id"]

    response = await client.get(
        f"/api/v1/modifier-groups/{group_b_id}", headers=auth_header_for(admin_a)
    )
    assert response.status_code == 404
