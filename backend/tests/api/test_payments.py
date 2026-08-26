"""
Tests de contrato HTTP de pagos y cierre de orden (08_MODULE_03_CAJA_SPEC.md
§H, §J). Mismo patrón que `tests/api/test_orders.py`/`test_cash_sessions.py`.
"""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_cash_register,
    make_category,
    make_company,
    make_location,
    make_payment_method,
    make_product,
    make_user,
    seed_company,
)


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin


async def _servida_order_with_open_session_via_http(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    precio_venta: Decimal = Decimal("10000"),
    tipo_medio: str = "efectivo",
) -> dict:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=precio_venta)
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company, tipo=tipo_medio)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"}
            ],
        },
        headers=headers,
    )
    order = order_response.json()
    item_id = order["items"][0]["id"]
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/send-to-kitchen", headers=headers)
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "en_preparacion"},
        headers=headers,
    )
    await client.patch(
        f"/api/v1/orders/{order['id']}/items/{item_id}/kitchen-status",
        json={"estado": "listo"},
        headers=headers,
    )
    await client.post(f"/api/v1/orders/{order['id']}/items/{item_id}/deliver", headers=headers)

    session_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    cash_session = session_response.json()

    return {
        "headers": headers,
        "order_id": order["id"],
        "cash_session_id": cash_session["id"],
        "payment_method_id": str(payment_method.id),
        "company": company,
        "location": location,
    }


@pytest.mark.asyncio
async def test_registrar_pago_devuelve_201_con_monto_y_vuelto(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "15000",
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 201
    body = response.json()
    assert body["monto"] == "10000.00"
    assert body["monto_recibido"] == "15000.00"
    assert body["vuelto"] == "5000.00"
    assert body["anulado"] is False


# --------------------------------------------------------------------------
# OrderDetailResponse.payments[] (08_MODULE_03_CAJA_SPEC.md v1.5 §H, gap
# real encontrado al cerrar el Incremento 3): siempre presente, igual que
# items[] — se verifica en los 3 endpoints que devuelven OrderDetailResponse.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_post_orders_incluye_payments_vacio_sin_pagos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
        },
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert response.json()["payments"] == []


@pytest.mark.asyncio
async def test_get_order_incluye_payments_con_los_datos_correctos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    payment_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
        },
        headers=ctx["headers"],
    )
    payment_id = payment_response.json()["id"]

    order_response = await client.get(f"/api/v1/orders/{ctx['order_id']}", headers=ctx["headers"])
    assert order_response.status_code == 200
    payments = order_response.json()["payments"]

    assert len(payments) == 1
    payment = payments[0]
    assert payment["id"] == payment_id
    assert payment["order_id"] == ctx["order_id"]
    assert payment["cash_session_id"] == ctx["cash_session_id"]
    assert payment["payment_method_id"] == ctx["payment_method_id"]
    assert payment["monto"] == "10000.00"
    assert payment["monto_recibido"] == "10000.00"
    assert payment["vuelto"] == "0.00"
    assert payment["anulado"] is False
    assert payment["anulado_en"] is None
    assert payment["anulado_por"] is None


@pytest.mark.asyncio
async def test_get_order_sin_pagos_devuelve_payments_vacio(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.get(f"/api/v1/orders/{ctx['order_id']}", headers=ctx["headers"])
    assert response.status_code == 200
    assert response.json()["payments"] == []


@pytest.mark.asyncio
async def test_cancel_order_incluye_payments_anulados(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Un pago ya ANULADO no bloquea §F.5b — la orden se puede anular
    igual, y la respuesta de POST /orders/{id}/cancel (también
    OrderDetailResponse) sigue mostrando ese pago en payments[]."""
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    payment_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "4000",
        },
        headers=ctx["headers"],
    )
    payment_id = payment_response.json()["id"]

    reasons_response = await client.get("/api/v1/cancellation-reasons", headers=ctx["headers"])
    reason_id = reasons_response.json()[0]["id"]

    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )

    cancel_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/cancel",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )
    assert cancel_response.status_code == 200
    body = cancel_response.json()
    assert body["estado_servicio"] == "anulada"
    assert len(body["payments"]) == 1
    assert body["payments"][0]["id"] == payment_id
    assert body["payments"][0]["anulado"] is True


@pytest.mark.asyncio
async def test_registrar_pago_sin_turno_abierto_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    await client.post(
        f"/api/v1/cash-sessions/{ctx['cash_session_id']}/close",
        json={"efectivo_contado": "0"},
        headers=ctx["headers"],
    )

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
        },
        headers=ctx["headers"],
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_registrar_pago_que_excede_saldo_en_medio_no_efectivo_da_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(
        client, db_session, precio_venta=Decimal("10000"), tipo_medio="tarjeta"
    )

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "15000",
        },
        headers=ctx["headers"],
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_registrar_pago_con_monto_recibido_negativo_da_422_de_pydantic(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "-1",
        },
        headers=ctx["headers"],
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_cerrar_orden_con_cuadre_exacto_devuelve_200(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
        },
        headers=ctx["headers"],
    )

    response = await client.post(f"/api/v1/orders/{ctx['order_id']}/close", headers=ctx["headers"])
    assert response.status_code == 200
    assert response.json()["estado_servicio"] == "cerrada"


@pytest.mark.asyncio
async def test_cerrar_orden_sin_pagos_da_422_con_saldo_pendiente(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.post(f"/api/v1/orders/{ctx['order_id']}/close", headers=ctx["headers"])
    assert response.status_code == 422
    assert "10000" in response.json()["detail"]


@pytest.mark.asyncio
async def test_cerrar_orden_dos_veces_da_409(client: AsyncClient, db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
        },
        headers=ctx["headers"],
    )
    first_close = await client.post(f"/api/v1/orders/{ctx['order_id']}/close", headers=ctx["headers"])
    assert first_close.status_code == 200

    second_close = await client.post(f"/api/v1/orders/{ctx['order_id']}/close", headers=ctx["headers"])
    assert second_close.status_code == 409


@pytest.mark.asyncio
async def test_cobrar_una_orden_no_servida_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=Decimal("10000"))
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    order_response = await client.post(
        "/api/v1/orders",
        json={
            "client_request_id": str(uuid.uuid4()),
            "location_id": str(location.id),
            "tipo": "mostrador",
            "items": [
                {"client_request_id": str(uuid.uuid4()), "product_id": str(product.id), "cantidad": "1"}
            ],
        },
        headers=headers,
    )
    order_id = order_response.json()["id"]
    session_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    cash_session_id = session_response.json()["id"]

    response = await client.post(
        f"/api/v1/orders/{order_id}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": "10000",
        },
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_anular_orden_con_pago_activo_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
    """§F.5b (v1.4): cancel_order (Módulo 02) rechaza si la orden tiene
    algún pago activo — modificación puntual, no cascada."""
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "4000",
        },
        headers=ctx["headers"],
    )

    reasons_response = await client.get("/api/v1/cancellation-reasons", headers=ctx["headers"])
    reason_id = reasons_response.json()[0]["id"]

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/cancel",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )
    assert response.status_code == 422

    order_response = await client.get(f"/api/v1/orders/{ctx['order_id']}", headers=ctx["headers"])
    assert order_response.json()["estado_servicio"] == "servida"


@pytest.mark.asyncio
async def test_void_payment_orden_servida_devuelve_200_anulado(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    payment_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "4000",
        },
        headers=ctx["headers"],
    )
    payment_id = payment_response.json()["id"]

    reasons_response = await client.get("/api/v1/cancellation-reasons", headers=ctx["headers"])
    reason_id = reasons_response.json()[0]["id"]

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id, "cancelacion_detalle": "Cobro erróneo"},
        headers=ctx["headers"],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["anulado"] is True
    assert body["cancellation_reason_id"] == reason_id


@pytest.mark.asyncio
async def test_void_payment_reabre_orden_cerrada_a_servida_de_punta_a_punta(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Criterio de aceptación explícito de §K, verificado de punta a
    punta vía HTTP: ADMIN anula el pago de una orden CERRADA -> el pago
    queda anulado y orders.estado_servicio vuelve a SERVIDA."""
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    payment_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
        },
        headers=ctx["headers"],
    )
    payment_id = payment_response.json()["id"]

    close_response = await client.post(f"/api/v1/orders/{ctx['order_id']}/close", headers=ctx["headers"])
    assert close_response.json()["estado_servicio"] == "cerrada"

    reasons_response = await client.get("/api/v1/cancellation-reasons", headers=ctx["headers"])
    reason_id = reasons_response.json()[0]["id"]

    void_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )
    assert void_response.status_code == 200
    assert void_response.json()["anulado"] is True

    order_response = await client.get(f"/api/v1/orders/{ctx['order_id']}", headers=ctx["headers"])
    assert order_response.json()["estado_servicio"] == "servida"


@pytest.mark.asyncio
async def test_void_payment_ya_anulado_da_422(client: AsyncClient, db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    payment_response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "4000",
        },
        headers=ctx["headers"],
    )
    payment_id = payment_response.json()["id"]
    reasons_response = await client.get("/api/v1/cancellation-reasons", headers=ctx["headers"])
    reason_id = reasons_response.json()[0]["id"]

    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )
    second_void = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments/{payment_id}/void",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )
    assert second_void.status_code == 422


# --------------------------------------------------------------------------
# Propina (gap real cerrado antes del frontend de Caja, 08_MODULE_03_CAJA_SPEC.md
# §F.4b): la API de creación de pago acepta `propina`, independiente del
# monto de venta usado para cuadrar la orden.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_registrar_pago_con_propina_devuelve_propina_en_response(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "15000",
            "propina": "1000",
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 201
    body = response.json()
    assert body["monto"] == "10000.00"
    assert body["monto_recibido"] == "15000.00"
    assert body["vuelto"] == "5000.00"
    assert body["propina"] == "1000.00"


@pytest.mark.asyncio
async def test_registrar_pago_sin_propina_devuelve_propina_cero(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
        },
        headers=ctx["headers"],
    )

    assert response.status_code == 201
    assert response.json()["propina"] == "0.00"


@pytest.mark.asyncio
async def test_registrar_pago_con_propina_negativa_da_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
            "propina": "-1",
        },
        headers=ctx["headers"],
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_orden_propina_total_refleja_suma_de_pagos_con_propina(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))

    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "4000",
            "propina": "500",
        },
        headers=ctx["headers"],
    )
    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "6000",
            "propina": "300",
        },
        headers=ctx["headers"],
    )

    order_response = await client.get(f"/api/v1/orders/{ctx['order_id']}", headers=ctx["headers"])
    body = order_response.json()
    assert body["propina_total"] == "800.00"
    assert body["total"] == "10000.00"


@pytest.mark.asyncio
async def test_pago_con_propina_de_otra_empresa_no_es_visible(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Aislamiento multi-tenant de propina: mismo criterio que cualquier
    otro dato de `payments` — una orden (y sus pagos/propinas) de la
    Empresa A nunca es visible para un usuario de la Empresa B."""
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments",
        json={
            "cash_session_id": ctx["cash_session_id"],
            "payment_method_id": ctx["payment_method_id"],
            "monto_recibido": "10000",
            "propina": "1000",
        },
        headers=ctx["headers"],
    )

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b = await _admin(db_session, company_b, location_b)

    response = await client.get(f"/api/v1/orders/{ctx['order_id']}", headers=auth_header_for(admin_b))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_void_payment_inexistente_da_404(client: AsyncClient, db_session: AsyncSession) -> None:
    ctx = await _servida_order_with_open_session_via_http(client, db_session, precio_venta=Decimal("10000"))
    reasons_response = await client.get("/api/v1/cancellation-reasons", headers=ctx["headers"])
    reason_id = reasons_response.json()[0]["id"]

    response = await client.post(
        f"/api/v1/orders/{ctx['order_id']}/payments/{uuid.uuid4()}/void",
        json={"cancellation_reason_id": reason_id},
        headers=ctx["headers"],
    )
    assert response.status_code == 404
