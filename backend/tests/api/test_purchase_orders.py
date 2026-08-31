"""
Tests de contrato HTTP de CRUD + transiciones de estado de purchase_orders/
purchase_items (12_MODULE_05_SPEC.md v1.0 §D, §E, §H, §J, Incremento 1).
Location-scoped, mismo patrón de aislamiento que
`tests/api/test_kitchen_stations.py`. Sin recepción todavía (§K,
Incremento 2) — `recibida_parcial`/`recibida_completa` no son alcanzables
por ningún endpoint de este incremento, ver
`tests/domain/test_purchase_order_transitions.py` para la matriz pura y
`test_cancelar_orden_recibida_parcial_es_rechazado`/
`test_cancelar_orden_recibida_completa_es_rechazado` abajo para la
confirmación a nivel API (estado forzado directo en la fila, ya que
ningún camino real de este incremento lo produce).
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
    make_purchase_item,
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


# --------------------------------------------------------------------------
# Crear / editar en borrador
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_crear_orden_de_compra_en_borrador_con_items(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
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
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["estado"] == "borrador"
    assert body["company_id"] == str(company.id)
    assert body["location_id"] == str(location.id)
    assert body["supplier_id"] == str(supplier.id)
    assert body["usuario_id"] == str(admin.id)
    assert len(body["items"]) == 1
    assert body["items"][0]["ingredient_id"] == str(ingredient.id)
    assert Decimal(body["items"][0]["cantidad_pedida"]) == Decimal("10")


@pytest.mark.asyncio
async def test_crear_orden_sin_items_es_valida(client: AsyncClient, db_session: AsyncSession) -> None:
    """No está especificado que una orden deba nacer con al menos un ítem —
    se puede armar incrementalmente vía PATCH mientras esté en borrador."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/purchase-orders",
        json={"location_id": str(location.id), "supplier_id": str(supplier.id), "fecha": "2026-08-31"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert response.json()["items"] == []


@pytest.mark.asyncio
async def test_crear_orden_con_cantidad_pedida_cero_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)

    response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
            "items": [
                {"ingredient_id": str(ingredient.id), "cantidad_pedida": "0", "costo_unitario_estimado": "500"}
            ],
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_orden_con_ingrediente_de_otra_empresa_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, supplier_a, _, admin_a, _ = await _setup(db_session)
    company_b = await make_company(db_session, razon_social="Empresa B")
    unit_b = await make_unit_of_measure(db_session, company_b)
    ingredient_b = await make_ingredient(db_session, company_b, unit_b)

    response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location_a.id),
            "supplier_id": str(supplier_a.id),
            "fecha": "2026-08-31",
            "items": [
                {
                    "ingredient_id": str(ingredient_b.id),
                    "cantidad_pedida": "10",
                    "costo_unitario_estimado": "500",
                }
            ],
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_crear_orden_con_proveedor_de_otra_empresa_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, _, ingredient_a, admin_a, _ = await _setup(db_session)
    company_b = await make_company(db_session, razon_social="Empresa B")
    supplier_b = await make_supplier(db_session, company_b)

    response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location_a.id),
            "supplier_id": str(supplier_b.id),
            "fecha": "2026-08-31",
        },
        headers=auth_header_for(admin_a),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_editar_items_en_borrador_reemplaza_el_set_completo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    unit = await make_unit_of_measure(db_session, company)
    otro_ingrediente = await make_ingredient(db_session, company, unit, nombre="Azúcar")
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)
    await make_purchase_item(db_session, order, ingredient, cantidad_pedida=Decimal("5"))

    response = await client.patch(
        f"/api/v1/purchase-orders/{order.id}",
        json={
            "items": [
                {
                    "ingredient_id": str(otro_ingrediente.id),
                    "cantidad_pedida": "20",
                    "costo_unitario_estimado": "300",
                }
            ]
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["ingredient_id"] == str(otro_ingrediente.id)
    assert Decimal(body["items"][0]["cantidad_pedida"]) == Decimal("20")


@pytest.mark.asyncio
async def test_editar_supplier_y_fecha_sin_tocar_items(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    otro_supplier = await make_supplier(db_session, company, nombre="Otro Proveedor")
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)
    await make_purchase_item(db_session, order, ingredient)

    response = await client.patch(
        f"/api/v1/purchase-orders/{order.id}",
        json={"supplier_id": str(otro_supplier.id), "fecha": "2026-09-01"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["supplier_id"] == str(otro_supplier.id)
    assert body["fecha"] == "2026-09-01"
    assert len(body["items"]) == 1


@pytest.mark.asyncio
async def test_editar_items_fuera_de_borrador_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)
    headers = auth_header_for(admin)

    send_response = await client.post(f"/api/v1/purchase-orders/{order.id}/send", headers=headers)
    assert send_response.status_code == 200
    assert send_response.json()["estado"] == "enviada"

    edit_response = await client.patch(
        f"/api/v1/purchase-orders/{order.id}",
        json={
            "items": [
                {
                    "ingredient_id": str(ingredient.id),
                    "cantidad_pedida": "1",
                    "costo_unitario_estimado": "1",
                }
            ]
        },
        headers=headers,
    )
    assert edit_response.status_code == 409


# --------------------------------------------------------------------------
# Enviar (borrador -> enviada)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enviar_orden_en_borrador(client: AsyncClient, db_session: AsyncSession) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/send", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "enviada"


@pytest.mark.asyncio
async def test_enviar_orden_que_ya_esta_enviada_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id, estado="enviada")

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/send", headers=auth_header_for(admin)
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_enviar_orden_cancelada_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(
        db_session, company, location, supplier, admin.id, estado="cancelada"
    )

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/send", headers=auth_header_for(admin)
    )
    assert response.status_code == 409


# --------------------------------------------------------------------------
# Cancelar (borrador/enviada -> cancelada)
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancelar_orden_desde_borrador(client: AsyncClient, db_session: AsyncSession) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/cancel", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "cancelada"


@pytest.mark.asyncio
async def test_cancelar_orden_desde_enviada(client: AsyncClient, db_session: AsyncSession) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id, estado="enviada")

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/cancel", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert response.json()["estado"] == "cancelada"


@pytest.mark.asyncio
async def test_cancelar_orden_ya_cancelada_es_rechazado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(
        db_session, company, location, supplier, admin.id, estado="cancelada"
    )

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/cancel", headers=auth_header_for(admin)
    )
    assert response.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("estado_forzado", ["recibida_parcial", "recibida_completa"])
async def test_cancelar_orden_en_estado_de_recepcion_es_rechazado(
    client: AsyncClient, db_session: AsyncSession, estado_forzado: str
) -> None:
    """`recibida_parcial`/`recibida_completa` no son alcanzables por ningún
    endpoint de este incremento (los produce `purchases`, Incremento 2,
    que todavía no existe) — se fuerza el estado directo en la fila para
    confirmar que, aunque llegara a existir esa fila, cancelar sigue
    rechazado tal como exige §E ("no desde recibida_parcial/
    recibida_completa -- ya hay stock real de por medio")."""
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(
        db_session, company, location, supplier, admin.id, estado=estado_forzado
    )

    response = await client.post(
        f"/api/v1/purchase-orders/{order.id}/cancel", headers=auth_header_for(admin)
    )
    assert response.status_code == 409


# --------------------------------------------------------------------------
# Lectura / aislamiento
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_orden_de_compra_incluye_items(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company, location, supplier, ingredient, admin, _ = await _setup(db_session)
    order = await make_purchase_order(db_session, company, location, supplier, admin.id)
    await make_purchase_item(db_session, order, ingredient)

    response = await client.get(
        f"/api/v1/purchase-orders/{order.id}", headers=auth_header_for(admin)
    )
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1


@pytest.mark.asyncio
async def test_orden_de_compra_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a, location_a, supplier_a, _, admin_a, _ = await _setup(db_session)
    order_a = await make_purchase_order(db_session, company_a, location_a, supplier_a, admin_a.id)

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b, _ = await _admin(db_session, company_b, location_b)

    response = await client.get(
        f"/api/v1/purchase-orders/{order_a.id}", headers=auth_header_for(admin_b)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_gerente_solo_ve_ordenes_de_sus_locales_autorizados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location_autorizado)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    order_autorizado = await make_purchase_order(
        db_session, company, location_autorizado, supplier, admin.id
    )
    await make_purchase_order(db_session, company, location_ajeno, supplier, admin.id)

    response = await client.get("/api/v1/purchase-orders", headers=auth_header_for(gerente))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == str(order_autorizado.id)


@pytest.mark.asyncio
async def test_gerente_no_puede_ver_orden_de_local_ajeno_directamente(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    supplier = await make_supplier(db_session, company)
    admin, roles = await _admin(db_session, company, location_autorizado)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    order_ajena = await make_purchase_order(db_session, company, location_ajeno, supplier, admin.id)

    response = await client.get(
        f"/api/v1/purchase-orders/{order_ajena.id}", headers=auth_header_for(gerente)
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_crear_orden_en_local_ajeno_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location_autorizado = await make_location(db_session, company, nombre="Local Autorizado")
    location_ajeno = await make_location(db_session, company, nombre="Local Ajeno")
    supplier = await make_supplier(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location_autorizado])

    response = await client.post(
        "/api/v1/purchase-orders",
        json={
            "location_id": str(location_ajeno.id),
            "supplier_id": str(supplier.id),
            "fecha": "2026-08-31",
        },
        headers=auth_header_for(gerente),
    )
    assert response.status_code == 403
