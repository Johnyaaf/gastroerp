"""
Tests de contrato HTTP de recepción de compras (12_MODULE_05_SPEC.md v1.2
§D, §E, §F.1-2, §H, §J): activación de COMPRA + recálculo de CPP, recepción
con y sin orden previa, transición automática de estado de la orden
(parcial vs. completa), y las 2 validaciones de §J agregadas al cerrar el
Incremento 2 y cerradas en el Incremento 3 (estado y coherencia de la
orden vinculada). La devolución a proveedor (§F.3-4) vive en
`test_purchase_returns.py`.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.ingredients.models import IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement
from gastroerp.domain.purchase_orders.models import PurchaseOrder
from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_ingredient_stock,
    make_location,
    make_purchase,
    make_purchase_order,
    make_supplier,
    make_unit_of_measure,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


async def _setup(db_session):
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit, nombre="Harina")
    admin, roles = await _admin(db_session, company, location)
    return company, location, supplier, ingredient, admin, roles


async def _get_ingredient_stock(db_session, ingredient_id, location_id) -> IngredientStock | None:
    stmt = select(IngredientStock).where(
        IngredientStock.ingredient_id == ingredient_id, IngredientStock.location_id == location_id
    )
    return (await db_session.execute(stmt)).scalar_one_or_none()


async def _get_purchase_order(db_session, order_id) -> PurchaseOrder:
    return await db_session.get(PurchaseOrder, order_id)


# --------------------------------------------------------------------------
# Recepción activa el stock y el CPP (§F.1)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_recepcion_sin_orden_previa_activa_stock_y_cpp(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "numero_documento": "FAC-001",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["purchase_order_id"] is None
    assert body["numero_documento"] == "FAC-001"
    assert len(body["items"]) == 1
    assert Decimal(body["items"][0]["cantidad_recibida"]) == Decimal("10")
    assert Decimal(body["items"][0]["cantidad_devuelta"]) == Decimal("0")

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock is not None
    assert stock.stock_actual == Decimal("10")
    assert stock.costo_promedio_ponderado == Decimal("500")

    movements_stmt = select(InventoryMovement).where(InventoryMovement.ingredient_stock_id == stock.id)
    movements = list((await db_session.execute(movements_stmt)).scalars().all())
    assert len(movements) == 1
    assert movements[0].tipo == "COMPRA"
    assert movements[0].purchase_receipt_item_id == uuid.UUID(body["items"][0]["id"])
    assert movements[0].stock_anterior == Decimal("0")
    assert movements[0].stock_posterior == Decimal("10")


@pytest.mark.asyncio
async def test_recepcion_con_stock_previo_recalcula_cpp_con_la_formula_exacta(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    await make_ingredient_stock(
        db_session,
        ingredient,
        location,
        stock_actual=Decimal("20"),
        costo_promedio_ponderado=Decimal("500"),
    )

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "800",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    # (20*500 + 10*800) / 30 = 600
    assert stock.stock_actual == Decimal("30")
    assert stock.costo_promedio_ponderado == Decimal("600")


@pytest.mark.asyncio
async def test_recepcion_con_varios_items_genera_un_movimiento_por_cada_uno(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    unit = await make_unit_of_measure(db_session, company)
    otro_ingrediente = await make_ingredient(db_session, company, unit, nombre="Azúcar")

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                },
                {
                    "ingredient_id": str(otro_ingrediente.id),
                    "cantidad_recibida": "5",
                    "costo_unitario_real": "300",
                },
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert len(response.json()["items"]) == 2

    stock_harina = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    stock_azucar = await _get_ingredient_stock(db_session, otro_ingrediente.id, location.id)
    assert stock_harina.stock_actual == Decimal("10")
    assert stock_azucar.stock_actual == Decimal("5")


# --------------------------------------------------------------------------
# Validaciones
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_recepcion_sin_items_es_rechazada(client: AsyncClient, db_session: AsyncSession) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/purchases",
        json={"location_id": str(location.id), "supplier_id": str(supplier.id), "fecha": "2026-08-31"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_recepcion_con_cantidad_recibida_cero_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {"ingredient_id": str(ingredient.id), "cantidad_recibida": "0", "costo_unitario_real": "500"}
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_recepcion_con_ingrediente_de_otra_empresa_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, supplier_a, _, admin_a, _ = await _setup(db_session)
    company_b = await make_company(db_session, razon_social="Empresa B")
    unit_b = await make_unit_of_measure(db_session, company_b)
    ingredient_b = await make_ingredient(db_session, company_b, unit_b)

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location_a.id),
            "supplier_id": str(supplier_a.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient_b.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_recepcion_con_orden_de_otra_empresa_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, supplier_a, ingredient_a, admin_a, _ = await _setup(db_session)
    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    supplier_b = await make_supplier(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)
    order_b = await make_purchase_order(
        db_session, company_b, location_b, supplier_b, admin_b.id, estado="enviada"
    )

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location_a.id),
            "supplier_id": str(supplier_a.id),
            "fecha": "2026-08-31",
            "purchase_order_id": str(order_b.id),
            "items": [
                {
                    "ingredient_id": str(ingredient_a.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------
# §J v1.2 — gaps cerrados en el Incremento 3: estado y coherencia de la
# orden vinculada.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("estado_no_receptivo", ["borrador", "cancelada", "recibida_completa"])
async def test_recepcion_contra_orden_en_estado_no_receptivo_es_rechazada(
    client: AsyncClient, db_session: AsyncSession, estado_no_receptivo: str
) -> None:
    """Solo se puede recibir contra una orden `enviada`/`recibida_parcial`
    (§J v1.2) — `borrador` (nunca se le pidió al proveedor), `cancelada` y
    `recibida_completa` quedan rechazadas."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(
        db_session, company, location, supplier, admin.id, estado=estado_no_receptivo
    )

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": str(order.id),
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("estado_receptivo", ["enviada", "recibida_parcial"])
async def test_recepcion_contra_orden_en_estado_receptivo_es_aceptada(
    client: AsyncClient, db_session: AsyncSession, estado_receptivo: str
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(
        db_session, company, location, supplier, admin.id, estado=estado_receptivo
    )

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": str(order.id),
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_recepcion_con_location_id_distinto_al_de_la_orden_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    otro_local = await make_location(db_session, company, nombre="Otro Local")
    order = await make_purchase_order(db_session, company, location, supplier, admin.id, estado="enviada")

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(otro_local.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": str(order.id),
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_recepcion_con_supplier_id_distinto_al_de_la_orden_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    otro_proveedor = await make_supplier(db_session, company, nombre="Otro Proveedor")
    order = await make_purchase_order(db_session, company, location, supplier, admin.id, estado="enviada")

    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(otro_proveedor.id),
            "fecha": "2026-08-31",
            "purchase_order_id": str(order.id),
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------
# Transición automática de estado de la orden (§E)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_recepcion_parcial_y_completa_por_acumulacion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)

    create_order_response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_pedida": "10",
                    "costo_unitario_estimado": "500",
                }
            ],
        },
        headers=headers,
    )
    assert create_order_response.status_code == 201
    order_id = create_order_response.json()["id"]

    send_response = await client.post(f"/api/v1/purchase-orders/{order_id}/send", headers=headers)
    assert send_response.status_code == 200

    # Primera recepción: 6 de 10 -> recibida_parcial.
    first_receipt = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": order_id,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "6",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=headers,
    )
    assert first_receipt.status_code == 201

    order_after_first = await _get_purchase_order(db_session, uuid.UUID(order_id))
    assert order_after_first.estado == "recibida_parcial"

    # Segunda recepción: 4 más (6+4=10) -> recibida_completa.
    second_receipt = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": order_id,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "4",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=headers,
    )
    assert second_receipt.status_code == 201

    order_after_second = await _get_purchase_order(db_session, uuid.UUID(order_id))
    assert order_after_second.estado == "recibida_completa"

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock.stock_actual == Decimal("10")


@pytest.mark.asyncio
async def test_recepcion_completa_de_una_sola_vez(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)

    create_order_response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_pedida": "10",
                    "costo_unitario_estimado": "500",
                }
            ],
        },
        headers=headers,
    )
    order_id = create_order_response.json()["id"]
    await client.post(f"/api/v1/purchase-orders/{order_id}/send", headers=headers)

    receipt_response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": order_id,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=headers,
    )
    assert receipt_response.status_code == 201

    order_after = await _get_purchase_order(db_session, uuid.UUID(order_id))
    assert order_after.estado == "recibida_completa"


@pytest.mark.asyncio
async def test_recepcion_con_multiples_items_algunos_incompletos_es_recibida_parcial(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    unit = await make_unit_of_measure(db_session, company)
    otro_ingrediente = await make_ingredient(db_session, company, unit, nombre="Azúcar")
    headers = auth_header_for(admin)

    create_order_response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_pedida": "10",
                    "costo_unitario_estimado": "500",
                },
                {
                    "ingredient_id": str(otro_ingrediente.id),
                    "cantidad_pedida": "5",
                    "costo_unitario_estimado": "300",
                },
            ],
        },
        headers=headers,
    )
    order_id = create_order_response.json()["id"]
    await client.post(f"/api/v1/purchase-orders/{order_id}/send", headers=headers)

    # Recibe el ingrediente 1 completo pero deja el 2 sin recibir nada.
    receipt_response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "purchase_order_id": order_id,
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=headers,
    )
    assert receipt_response.status_code == 201

    order_after = await _get_purchase_order(db_session, uuid.UUID(order_id))
    assert order_after.estado == "recibida_parcial"


# --------------------------------------------------------------------------
# Lectura / aislamiento
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_purchase_incluye_items(client: AsyncClient, db_session: AsyncSession) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    create_response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin),
    )
    purchase_id = create_response.json()["id"]

    response = await client.get(f"/api/v1/purchases/{purchase_id}", headers=auth_header_for(admin))
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1


@pytest.mark.asyncio
async def test_purchase_de_otra_empresa_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    company_a, location_a, supplier_a, ingredient_a, admin_a, _ = await _setup(db_session)
    create_response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location_a.id),
            "supplier_id": str(supplier_a.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient_a.id),
                    "cantidad_recibida": "10",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=auth_header_for(admin_a),
    )
    purchase_id = create_response.json()["id"]

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get(
        f"/api/v1/purchases/{purchase_id}", headers=auth_header_for(admin_b)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_gerente_solo_ve_compras_de_sus_locales_autorizados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    supplier = await make_supplier(db_session, company)
    unit = await make_unit_of_measure(db_session, company)
    ingredient = await make_ingredient(db_session, company, unit)
    admin, roles = await _admin(db_session, company, location_autorizado)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    purchase_autorizada = await make_purchase(db_session, company, location_autorizado, supplier, admin.id)
    await make_purchase(db_session, company, location_ajeno, supplier, admin.id)

    response = await client.get("/api/v1/purchases", headers=auth_header_for(gerente))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == str(purchase_autorizada.id)
