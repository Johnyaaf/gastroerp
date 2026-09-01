"""
Tests de consumo real de inventario al enviar a comanda + reversión al
cancelar (10_MODULE_04_SPEC.md v1.3 §E.1, §E.3, Incremento 3 de Módulo 04
— modifica `send_to_kitchen`/`cancel_item` de Módulo 02).
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.ingredients.models import IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement
from gastroerp.domain.orders.models import OrderItem
from tests.conftest import (
    auth_header_for,
    get_cancellation_reason,
    make_category,
    make_company,
    make_ingredient,
    make_ingredient_stock,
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


async def _setup_recipe(db_session, company, location, *, cantidad="2", merma_pct="0.10"):
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Harina")
    recipe = await make_recipe(db_session, product, rendimiento_porciones=1)
    recipe_item = await make_recipe_item(
        db_session, recipe, ingredient, unit, cantidad=Decimal(cantidad), merma_pct=Decimal(merma_pct)
    )
    return category, product, unit, ingredient, recipe, recipe_item


async def _get_ingredient_stock(db_session, ingredient_id, location_id) -> IngredientStock | None:
    stmt = select(IngredientStock).where(
        IngredientStock.ingredient_id == ingredient_id, IngredientStock.location_id == location_id
    )
    return (await db_session.execute(stmt)).scalar_one_or_none()


async def _movements_for_item(db_session, order_item_id) -> list[InventoryMovement]:
    stmt = select(InventoryMovement).where(InventoryMovement.order_item_id == order_item_id)
    return list((await db_session.execute(stmt)).scalars().all())


async def _get_order_item(db_session, order_item_id) -> OrderItem:
    stmt = select(OrderItem).where(OrderItem.id == order_item_id)
    return (await db_session.execute(stmt)).scalar_one()


# --------------------------------------------------------------------------
# Consumo real al enviar a comanda (§E.1)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enviar_a_comanda_con_receta_consume_inventario_real(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0.10"
    )
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["estado"] == "recibido"
    assert body["recipe_id"] == str(recipe.id)

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock is not None
    # cantidad=2 * order_item.cantidad=1 * (1 + merma_pct=0.10) = 2.2
    assert stock.stock_actual == Decimal("0") - Decimal("2.2")

    movements = await _movements_for_item(db_session, item_id)
    assert len(movements) == 1
    assert movements[0].tipo == "VENTA_CONSUMO_RECETA"
    assert movements[0].ingredient_stock_id == stock.id
    assert movements[0].cantidad == Decimal("2.2")
    assert movements[0].stock_anterior == Decimal("0")
    assert movements[0].stock_posterior == Decimal("-2.2")


@pytest.mark.asyncio
async def test_enviar_a_comanda_crea_ingredient_stock_automaticamente_si_no_existe(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """§D: "nadie necesita dar de alta manualmente el stock de cada
    ingrediente en cada local antes de poder usarlo"."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    assert await _get_ingredient_stock(db_session, ingredient.id, location.id) is None

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock is not None


@pytest.mark.asyncio
async def test_enviar_a_comanda_sin_receta_no_consume_nada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """products.tiene_receta = False: sin cambios de comportamiento (bebidas
    embotelladas, etc.) — mismo camino que antes de este incremento."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=False)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 200
    assert response.json()["recipe_id"] is None

    movements = await _movements_for_item(db_session, item_id)
    assert movements == []

    item = await _get_order_item(db_session, item_id)
    # Sin receta: NULL ("sin costo registrado"), nunca cero (14_MODULE_06_SPEC.md §F.3).
    assert item.costo_receta_historico is None


@pytest.mark.asyncio
async def test_enviar_a_comanda_con_stock_insuficiente_no_bloquea(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """§O punto 2, ya cerrado: stock insuficiente no bloquea el envío a
    comanda, el movimiento se genera igual y stock_actual queda negativo."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="100", merma_pct="0"
    )
    await make_ingredient_stock(db_session, ingredient, location, stock_actual=Decimal("5"))
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 200

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock.stock_actual == Decimal("5") - Decimal("100")
    assert stock.stock_actual < 0


@pytest.mark.asyncio
async def test_recipe_item_no_descontable_no_genera_movimiento(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    unit = await make_unit_of_measure(db_session, company)
    ingredient_descontable = await make_ingredient(db_session, company, unit, nombre="Harina")
    ingredient_informativo = await make_ingredient(db_session, company, unit, nombre="Sal (al gusto)")
    recipe = await make_recipe(db_session, product, rendimiento_porciones=1)
    await make_recipe_item(
        db_session, recipe, ingredient_descontable, unit, cantidad=Decimal("1"), es_descontable=True
    )
    await make_recipe_item(
        db_session, recipe, ingredient_informativo, unit, cantidad=Decimal("1"), es_descontable=False
    )
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    movements = await _movements_for_item(db_session, item_id)
    assert len(movements) == 1

    stock_descontable = await _get_ingredient_stock(db_session, ingredient_descontable.id, location.id)
    assert stock_descontable is not None
    stock_informativo = await _get_ingredient_stock(db_session, ingredient_informativo.id, location.id)
    assert stock_informativo is None


@pytest.mark.asyncio
async def test_enviar_a_comanda_con_tiene_receta_pero_sin_receta_vigente_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------
# Snapshot de costo histórico (14_MODULE_06_SPEC.md §D, Incremento 1 del
# Módulo 06 — order_items.costo_receta_historico, fijado por send_to_kitchen).
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enviar_a_comanda_con_receta_fija_costo_receta_historico(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0.10"
    )
    await make_ingredient_stock(
        db_session, ingredient, location, costo_promedio_ponderado=Decimal("500")
    )
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 200

    # cantidad consumida = 2 * order_item.cantidad(1) * (1 + 0.10) = 2.2;
    # costo_unitario del movimiento = costo_promedio_ponderado = 500.
    item = await _get_order_item(db_session, item_id)
    assert item.costo_receta_historico == Decimal("1100")

    movements = await _movements_for_item(db_session, item_id)
    assert len(movements) == 1
    assert item.costo_receta_historico == movements[0].cantidad * movements[0].costo_unitario


@pytest.mark.asyncio
async def test_costo_receta_historico_null_si_ningun_recipe_item_es_descontable(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """tiene_receta=True pero ningún ítem de la receta es descontable: no se
    genera ningún inventory_movement, así que costo_receta_historico queda
    NULL igual que si no tuviera receta (nunca 0 — "no se generó ningún
    movimiento de consumo", §D)."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Sal (al gusto)")
    recipe = await make_recipe(db_session, product, rendimiento_porciones=1)
    await make_recipe_item(
        db_session, recipe, ingredient, unit, cantidad=Decimal("1"), es_descontable=False
    )
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers
    )
    assert response.status_code == 200

    movements = await _movements_for_item(db_session, item_id)
    assert movements == []

    item = await _get_order_item(db_session, item_id)
    assert item.costo_receta_historico is None


@pytest.mark.asyncio
async def test_costo_receta_historico_no_se_recalcula_si_una_compra_nueva_cambia_el_cpp(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Mismo principio de histórico fijo que ya protege a precio_unitario
    (§F.2): una compra nueva que actualiza costo_promedio_ponderado del
    ingrediente NO altera el costo_receta_historico ya fijado en una venta
    pasada."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0"
    )
    await make_ingredient_stock(
        db_session, ingredient, location, costo_promedio_ponderado=Decimal("500")
    )
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    item = await _get_order_item(db_session, item_id)
    assert item.costo_receta_historico == Decimal("1000")

    # Simula una recepción de compra posterior que sube el CPP del
    # ingrediente (mismo efecto que registrar una nueva `purchases`).
    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    stock.costo_promedio_ponderado = Decimal("900")
    await db_session.flush()

    item_after = await _get_order_item(db_session, item_id)
    assert item_after.costo_receta_historico == Decimal("1000")


@pytest.mark.asyncio
async def test_costo_receta_historico_no_se_recalcula_si_se_edita_la_receta_despues(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Mismo principio: editar la receta después de la venta (vía
    PATCH /recipes/{id}, que versiona — nunca muta la versión ya usada, ver
    `test_versionado_receta_no_cambia_costo_de_venta_historica`) no altera
    el costo_receta_historico ya fijado en esa venta."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, tiene_receta=True)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Harina")
    await make_ingredient_stock(
        db_session, ingredient, location, costo_promedio_ponderado=Decimal("500")
    )
    admin, _ = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    create_response = await client.post(
        "/api/v1/recipes",
        json={
            "product_id": str(product.id),
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad": "2",
                    "unit_of_measure_id": str(unit.id),
                    "merma_pct": "0",
                }
            ],
        },
        headers=headers,
    )
    assert create_response.status_code == 201
    recipe_id = create_response.json()["id"]

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    item = await _get_order_item(db_session, item_id)
    assert item.costo_receta_historico == Decimal("1000")

    # "Editar" la receta: PATCH crea la v2, la v1 ya usada en la venta queda
    # con vigente_hasta seteado — nunca se muta en el lugar.
    update_response = await client.patch(
        f"/api/v1/recipes/{recipe_id}",
        json={
            "rendimiento_porciones": 1,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad": "50",
                    "unit_of_measure_id": str(unit.id),
                    "merma_pct": "0",
                }
            ],
        },
        headers=headers,
    )
    assert update_response.status_code == 200
    assert update_response.json()["version"] == 2

    item_after = await _get_order_item(db_session, item_id)
    assert item_after.costo_receta_historico == Decimal("1000")


# --------------------------------------------------------------------------
# Reversión de inventario al cancelar (§E.3)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancelar_item_consumido_sin_disposition_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_cancelar_item_consumido_con_merma_no_devuelve_stock(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0"
    )
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    stock_after_consumption = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock_after_consumption.stock_actual == Decimal("-2")

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id), "inventory_disposition": "merma"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "cancelado"

    stock_after_cancel = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock_after_cancel.stock_actual == Decimal("-2")

    movements = await _movements_for_item(db_session, item_id)
    assert len(movements) == 2
    consumo = next(m for m in movements if m.tipo == "VENTA_CONSUMO_RECETA")
    merma = next(m for m in movements if m.tipo == "MERMA")
    assert merma.movimiento_reversa_de_id == consumo.id
    assert merma.cancellation_reason_id == reason.id
    assert merma.stock_anterior == merma.stock_posterior == Decimal("-2")


@pytest.mark.asyncio
async def test_cancelar_item_consumido_con_devolucion_venta_devuelve_stock(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0"
    )
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id), "inventory_disposition": "devolucion_venta"},
        headers=headers,
    )
    assert response.status_code == 200

    stock_after_cancel = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock_after_cancel.stock_actual == Decimal("0")

    movements = await _movements_for_item(db_session, item_id)
    assert len(movements) == 2
    reversal = next(m for m in movements if m.tipo == "AJUSTE_POSITIVO")
    assert reversal.stock_anterior == Decimal("-2")
    assert reversal.stock_posterior == Decimal("0")
    assert reversal.cantidad == Decimal("2")


@pytest.mark.asyncio
async def test_cancelar_item_nunca_enviado_a_cocina_no_exige_disposition(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Un ítem `nuevo` (recipe_id NULL) nunca consumió nada — cancelarlo no
    exige inventory_disposition, sin importar tiene_receta."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(db_session, company, location)
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "cancelado"


# --------------------------------------------------------------------------
# Permisos de la cancelación ampliada (§E.3, §O punto 1)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancelar_desde_nuevo_sigue_usando_order_items_manage_sin_cambios(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Regresión explícita pedida en el Incremento 3: `nuevo` (sin consumo)
    sigue alcanzándole `order_items.manage` a CAJERO/GARZÓN, sin cambios."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(garzon)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=headers,
    )
    assert response.status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [
        ("ADMIN", 200),
        ("GERENTE", 200),
        ("CAJERO", 403),
        ("GARZON", 403),
        ("COCINA", 403),
    ],
)
async def test_cancelar_desde_recibido_requiere_cancel_in_progress(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    """Límite ampliado (§E.3, §O punto 1): `recibido` en adelante ya implica
    consumo real, requiere `order_items.cancel_in_progress` — antes de este
    incremento, `recibido` todavía alcanzaba con `order_items.manage`."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category)  # tiene_receta=False: cancela sin exigir disposition
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)

    order = await _create_order_with_item(
        client, auth_header_for(admin), str(location.id), str(product.id)
    )
    item_id = order["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=auth_header_for(admin)
    )

    response = await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_id}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


# --------------------------------------------------------------------------
# Merma automática en cascada de anulación completa (10_MODULE_04_SPEC.md
# v1.7 §E.7, §K.6, Incremento 5 — corrige `cancel_order` de Módulo 02)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancelar_orden_con_item_consumido_genera_merma_automatica_sin_revertir_stock(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Anular la orden completa (no ítem por ítem) con un ítem que ya
    consumió receta: se genera un movimiento MERMA automático (nunca
    pregunta merma/devolución, nunca reversa) con el motivo heredado de la
    orden, y el stock queda igual que después del consumo original."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    _, product, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0"
    )
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(client, headers, str(location.id), str(product.id))
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)

    stock_after_consumption = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock_after_consumption.stock_actual == Decimal("-2")

    response = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["estado_servicio"] == "anulada"
    assert body["items"][0]["estado"] == "cancelado"

    # Nunca reversa (§E.7): el stock queda exactamente igual que después del
    # consumo, no vuelve a 0.
    stock_after_cancel = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock_after_cancel.stock_actual == Decimal("-2")

    movements = await _movements_for_item(db_session, item_id)
    assert len(movements) == 2
    consumo = next(m for m in movements if m.tipo == "VENTA_CONSUMO_RECETA")
    merma = next(m for m in movements if m.tipo == "MERMA")
    assert merma.movimiento_reversa_de_id == consumo.id
    # Motivo heredado del cancellation_reason_id de la orden, no uno pedido
    # ítem por ítem.
    assert merma.cancellation_reason_id == reason.id
    assert merma.stock_anterior == merma.stock_posterior == Decimal("-2")


@pytest.mark.asyncio
async def test_cancelar_orden_con_items_mixtos_solo_genera_merma_para_el_que_consumio(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Orden con dos ítems: uno con receta ya enviado a cocina (consumió) y
    otro sin receta que nunca consumió nada. La cascada de anulación solo
    genera MERMA para el primero — el segundo se cancela exactamente igual
    que hoy, sin ningún movimiento asociado."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    _, product_con_receta, unit, ingredient, recipe, recipe_item = await _setup_recipe(
        db_session, company, location, cantidad="2", merma_pct="0"
    )
    product_sin_receta = await make_product(db_session, company, category, nombre="Bebida embotellada")
    admin, _ = await _admin(db_session, company, location)
    await seed_global_catalogs(db_session)
    reason = await get_cancellation_reason(db_session)
    headers = auth_header_for(admin)

    order = await _create_order_with_item(
        client, headers, str(location.id), str(product_con_receta.id)
    )
    item_con_receta_id = order["items"][0]["id"]
    await client.post(
        f"/api/v1/orders/{order['id']}/items/{item_con_receta_id}/send-to-kitchen", headers=headers
    )

    add_item_response = await client.post(
        f"/api/v1/orders/{order['id']}/items",
        json={
            "client_request_id": str(uuid.uuid4()),
            "product_id": str(product_sin_receta.id),
            "cantidad": "1",
        },
        headers=headers,
    )
    assert add_item_response.status_code == 201
    item_sin_receta_id = add_item_response.json()["id"]
    assert add_item_response.json()["recipe_id"] is None

    response = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        json={"cancellation_reason_id": str(reason.id)},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    items_by_id = {item["id"]: item for item in body["items"]}
    assert items_by_id[item_con_receta_id]["estado"] == "cancelado"
    assert items_by_id[item_sin_receta_id]["estado"] == "cancelado"

    movements_con_receta = await _movements_for_item(db_session, item_con_receta_id)
    assert len(movements_con_receta) == 2  # consumo original + merma automática
    assert any(m.tipo == "MERMA" for m in movements_con_receta)

    movements_sin_receta = await _movements_for_item(db_session, item_sin_receta_id)
    assert movements_sin_receta == []
