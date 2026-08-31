"""
Tests de contrato HTTP de devolución a proveedor (12_MODULE_05_SPEC.md
v1.2 §F.3-4, §G, §I, §J, Incremento 3): genera `DEVOLUCION_COMPRA`,
decrementa `stock_actual`, acumula `cantidad_devuelta`, NUNCA recalcula el
CPP, motivo de texto libre obligatorio, siempre auditada.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.audit.models import AuditLog
from gastroerp.domain.ingredients.models import IngredientStock
from gastroerp.domain.inventory_movements.models import InventoryMovement
from tests.conftest import (
    auth_header_for,
    make_company,
    make_ingredient,
    make_location,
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


async def _get_ingredient_stock(db_session, ingredient_id, location_id) -> IngredientStock:
    stmt = select(IngredientStock).where(
        IngredientStock.ingredient_id == ingredient_id, IngredientStock.location_id == location_id
    )
    return (await db_session.execute(stmt)).scalar_one()


async def _receive(client: AsyncClient, headers: dict, location_id, supplier_id, ingredient_id) -> dict:
    response = await client.post(
        "/api/v1/purchases",
        json={
            "location_id": str(location_id),
            "supplier_id": str(supplier_id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient_id),
                    "cantidad_recibida": "20",
                    "costo_unitario_real": "500",
                }
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_devolucion_exitosa_decrementa_stock_y_acumula_cantidad_devuelta(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "5", "motivo": "Llegó dañado"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert Decimal(body["cantidad_devuelta"]) == Decimal("5")
    assert Decimal(body["cantidad_recibida"]) == Decimal("20")

    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock.stock_actual == Decimal("15")

    movements_stmt = select(InventoryMovement).where(InventoryMovement.ingredient_stock_id == stock.id)
    movements = list((await db_session.execute(movements_stmt)).scalars().all())
    assert len(movements) == 2  # COMPRA original + DEVOLUCION_COMPRA
    devolucion = next(m for m in movements if m.tipo == "DEVOLUCION_COMPRA")
    assert devolucion.purchase_receipt_item_id == uuid.UUID(receipt_item_id)
    assert devolucion.cantidad == Decimal("5")
    assert devolucion.stock_anterior == Decimal("20")
    assert devolucion.stock_posterior == Decimal("15")
    assert devolucion.observacion == "Llegó dañado"


@pytest.mark.asyncio
async def test_devolucion_no_recalcula_el_cpp(client: AsyncClient, db_session: AsyncSession) -> None:
    """§F.3, ya cerrado: el costo ya quedó promediado al recibir, una
    devolución no deshace un promedio — solo se ajusta `stock_actual`."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    stock_before = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    cpp_before = stock_before.costo_promedio_ponderado
    assert cpp_before == Decimal("500")

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "8", "motivo": "No es lo pedido"},
        headers=headers,
    )
    assert response.status_code == 200

    stock_after = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock_after.costo_promedio_ponderado == cpp_before
    assert stock_after.stock_actual == Decimal("12")


@pytest.mark.asyncio
async def test_devolucion_que_excede_lo_disponible_neto_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "21", "motivo": "No es lo pedido"},
        headers=headers,
    )
    assert response.status_code == 422

    # No se aplicó ningún efecto — stock intacto, sin movimiento generado.
    stock = await _get_ingredient_stock(db_session, ingredient.id, location.id)
    assert stock.stock_actual == Decimal("20")
    movements_stmt = select(InventoryMovement).where(InventoryMovement.ingredient_stock_id == stock.id)
    movements = list((await db_session.execute(movements_stmt)).scalars().all())
    assert len(movements) == 1


@pytest.mark.asyncio
async def test_devoluciones_acumuladas_no_pueden_exceder_lo_recibido(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Segunda devolución que, sumada a la primera ya acumulada, excede
    `cantidad_recibida` → rechazada (validado contra `cantidad_recibida -
    cantidad_devuelta` ya acumulada, no solo contra `cantidad_recibida`)."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    first = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "15", "motivo": "Motivo 1"},
        headers=headers,
    )
    assert first.status_code == 200
    assert Decimal(first.json()["cantidad_devuelta"]) == Decimal("15")

    second = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "6", "motivo": "Motivo 2"},
        headers=headers,
    )
    # Disponible neto tras la primera: 20 - 15 = 5; pedir 6 excede.
    assert second.status_code == 422

    third = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "5", "motivo": "Motivo 3"},
        headers=headers,
    )
    assert third.status_code == 200
    assert Decimal(third.json()["cantidad_devuelta"]) == Decimal("20")


@pytest.mark.asyncio
async def test_devolucion_con_cantidad_cero_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "0", "motivo": "Motivo"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_devolucion_sin_motivo_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "5", "motivo": "   "},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_devolucion_de_item_inexistente_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{uuid.uuid4()}/return",
        json={"cantidad_devuelta": "5", "motivo": "Motivo"},
        headers=headers,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_devolucion_de_item_de_otra_compra_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """El `receipt_item_id` debe pertenecer a la `purchase_id` de la URL,
    no a cualquier recepción de la misma empresa."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase_1 = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    purchase_2 = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_of_purchase_2 = purchase_2["items"][0]["id"]

    response = await client.post(
        f"/api/v1/purchases/{purchase_1['id']}/receipt-items/{receipt_item_of_purchase_2}/return",
        json={"cantidad_devuelta": "5", "motivo": "Motivo"},
        headers=headers,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_devolucion_queda_auditada(client: AsyncClient, db_session: AsyncSession) -> None:
    """§I: devolución a proveedor es acción sensible, siempre auditada
    (a diferencia de la recepción normal, que no genera un AuditLog
    separado — el propio inventory_movements COMPRA ya es su registro)."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    headers = auth_header_for(admin)
    purchase = await _receive(client, headers, location.id, supplier.id, ingredient.id)
    receipt_item_id = purchase["items"][0]["id"]

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "5", "motivo": "Llegó dañado"},
        headers=headers,
    )
    assert response.status_code == 200

    audit_stmt = select(AuditLog).where(AuditLog.entidad_id == uuid.UUID(receipt_item_id))
    audit_rows = list((await db_session.execute(audit_stmt)).scalars().all())
    assert len(audit_rows) == 1
    audit = audit_rows[0]
    assert audit.accion == "purchase_receipt_item.return"
    assert audit.entidad == "purchase_receipt_item"
    assert audit.usuario_id == admin.id
    assert audit.valor_nuevo["motivo"] == "Llegó dañado"


@pytest.mark.asyncio
async def test_devolucion_de_compra_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, supplier_a, ingredient_a, admin_a, _ = await _setup(db_session)
    headers_a = auth_header_for(admin_a)
    purchase = await _receive(client, headers_a, location_a.id, supplier_a.id, ingredient_a.id)
    receipt_item_id = purchase["items"][0]["id"]

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.post(
        f"/api/v1/purchases/{purchase['id']}/receipt-items/{receipt_item_id}/return",
        json={"cantidad_devuelta": "5", "motivo": "Motivo"},
        headers=auth_header_for(admin_b),
    )
    assert response.status_code == 404
