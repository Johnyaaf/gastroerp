"""
Tests de contrato HTTP de `GET /api/v1/inventory-movements`
(10_MODULE_04_SPEC.md v1.5 §D, §H, §K.4, Incremento 4). Solo lectura — los
movimientos reales los siguen generando únicamente `send_to_kitchen`/
`cancel_item` (Incremento 3), acá solo se listan/filtran.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.ingredients.models import IngredientStock
from tests.conftest import (
    auth_header_for,
    get_cancellation_reason,
    make_category,
    make_company,
    make_ingredient,
    make_location,
    make_product,
    make_recipe,
    make_recipe_item,
    make_unit_of_measure,
    make_user,
    seed_company,
    seed_global_catalogs,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


async def _setup_recipe(db_session, company, location, *, cantidad="2"):
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Harina")
    recipe = await make_recipe(db_session, product, rendimiento_porciones=1)
    recipe_item = await make_recipe_item(
        db_session, recipe, ingredient, unit, cantidad=Decimal(cantidad), merma_pct=Decimal("0")
    )
    return product, unit, ingredient, recipe, recipe_item


async def _create_order_with_item(
    client: AsyncClient, headers: dict, location_id: str, product_id: str
) -> dict:
    response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": location_id,
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": product_id, "cantidad": "1"}
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_lista_movimientos_generados_por_consumo_real(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    response = await client.get("/api/v1/inventory-movements", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    movement = body["items"][0]
    assert movement["tipo"] == "VENTA_CONSUMO_RECETA"
    assert movement["order_item_id"] == item_id
    assert Decimal(movement["cantidad"]) == Decimal("2")


@pytest.mark.asyncio
async def test_movimiento_expone_ingredient_id_y_location_id_reales(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Incremento 5 (10_MODULE_04_SPEC.md v1.7 §K.6): `ingredient_id`/
    `location_id` en la respuesta deben coincidir con la fila real de
    `ingredient_stocks` a la que apunta `ingredient_stock_id` — antes de
    este incremento la respuesta no exponía ninguno de los dos."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    response = await client.get("/api/v1/inventory-movements", headers=headers)
    assert response.status_code == 200
    movement = response.json()["items"][0]

    stock_stmt = select(IngredientStock).where(IngredientStock.id == uuid.UUID(movement["ingredient_stock_id"]))
    stock = (await db_session.execute(stock_stmt)).scalar_one()
    assert movement["ingredient_id"] == str(stock.ingredient_id) == str(ingredient.id)
    assert movement["location_id"] == str(stock.location_id) == str(location.id)


@pytest.mark.asyncio
async def test_filtra_movimientos_por_ingredient_id(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    otro_ingredient = await make_ingredient(db_session, company, unit, nombre="Otro")
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    response = await client.get(
        "/api/v1/inventory-movements",
        params={"ingredient_id": str(otro_ingredient.id)},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 0

    response = await client.get(
        "/api/v1/inventory-movements", params={"ingredient_id": str(ingredient.id)}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1


@pytest.mark.asyncio
async def test_filtra_movimientos_por_tipo(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)
    await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id), "inventory_disposition": "devolucion_venta"},
        headers=headers,
    )

    all_response = await client.get("/api/v1/inventory-movements", headers=headers)
    assert all_response.json()["total"] == 2

    consumo_response = await client.get(
        "/api/v1/inventory-movements", params={"tipo": "VENTA_CONSUMO_RECETA"}, headers=headers
    )
    assert consumo_response.json()["total"] == 1
    assert consumo_response.json()["items"][0]["tipo"] == "VENTA_CONSUMO_RECETA"

    reversa_response = await client.get(
        "/api/v1/inventory-movements", params={"tipo": "AJUSTE_POSITIVO"}, headers=headers
    )
    assert reversa_response.json()["total"] == 1
    reversa = reversa_response.json()["items"][0]
    assert reversa["tipo"] == "AJUSTE_POSITIVO"
    assert reversa["movimiento_reversa_de_id"] == consumo_response.json()["items"][0]["id"]


@pytest.mark.asyncio
async def test_filtra_movimientos_por_rango_de_fecha_excluye_fuera_de_rango(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    # Rango que no incluye hoy: 0 resultados.
    response = await client.get(
        "/api/v1/inventory-movements",
        params={"fecha_desde": "2000-01-01", "fecha_hasta": "2000-01-02"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_movimientos_de_ingrediente_de_otra_empresa_no_se_ven(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    product_a, unit_a, ingredient_a, recipe_a, recipe_item_a = await _setup_recipe(
        db_session, company_a, location_a
    )
    admin_a, _ = await _admin(db_session, company_a, location_a)
    headers_a = auth_header_for(admin_a)

    order = await _create_order_with_item(client, headers_a, str(location_a.id), str(product_a.id))
    item_id = order["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers_a
    )

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get("/api/v1/inventory-movements", headers=auth_header_for(admin_b))
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_gerente_solo_ve_movimientos_de_sus_locales_autorizados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    recipe = await make_recipe(db_session, product, rendimiento_porciones=1)
    await make_recipe_item(db_session, recipe, ingredient, unit, cantidad=Decimal("1"))
    admin, roles = await _admin(db_session, company, location_autorizado)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    order_autorizado = await _create_order_with_item(
        client, auth_header_for(admin), str(location_autorizado.id), str(product.id)
    )
    item_autorizado_id = order_autorizado["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order_autorizado['id']}/items/{item_autorizado_id}/send-to-kitchen",
        headers=auth_header_for(admin),
    )

    order_ajeno = await _create_order_with_item(
        client, auth_header_for(admin), str(location_ajeno.id), str(product.id)
    )
    item_ajeno_id = order_ajeno["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order_ajeno['id']}/items/{item_ajeno_id}/send-to-kitchen",
        headers=auth_header_for(admin),
    )

    response = await client.get("/api/v1/inventory-movements", headers=auth_header_for(gerente))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["order_item_id"] == item_autorizado_id
