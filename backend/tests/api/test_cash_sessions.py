"""Tests de contrato HTTP de Caja (08_MODULE_03_CAJA_SPEC.md §H, §J)."""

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


async def _servida_order_with_payment_via_http(
    client: AsyncClient,
    db_session: AsyncSession,
    *,
    precio_venta: Decimal = Decimal("10000"),
    propina: Decimal = Decimal("0"),
) -> dict:
    """Duplicación deliberada de `tests/api/test_payments.py::
    _servida_order_with_open_session_via_http` (mismo criterio de
    duplicación entre archivos de test ya usado en el módulo) más el
    registro del pago, para no acoplar este archivo a `test_payments.py`."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    category = await make_category(db_session, company)
    product = await make_product(db_session, company, category, precio_venta=precio_venta)
    register = await make_cash_register(db_session, company, location)
    payment_method = await make_payment_method(db_session, company, tipo="efectivo")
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
    cash_session_id = session_response.json()["id"]

    payment_response = await client.post(
        f"/api/v1/orders/{order['id']}/payments",
        json={
            "cash_session_id": cash_session_id,
            "payment_method_id": str(payment_method.id),
            "monto_recibido": str(precio_venta),
            "propina": str(propina),
        },
        headers=headers,
    )

    return {
        "headers": headers,
        "order_id": order["id"],
        "cash_session_id": cash_session_id,
        "payment_id": payment_response.json()["id"],
        "company": company,
        "location": location,
    }


@pytest.mark.asyncio
async def test_abrir_turno_devuelve_201_y_estado_abierta(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "50000"},
        headers=auth_header_for(admin),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["estado"] == "abierta"
    assert body["cash_register_id"] == str(register.id)
    assert body["fondo_inicial"] == "50000.00"
    assert body["cerrada_en"] is None
    assert body["efectivo_esperado"] is None
    assert body["efectivo_contado"] is None
    assert body["diferencia"] is None


@pytest.mark.asyncio
async def test_abrir_segundo_turno_en_la_misma_caja_da_409(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    first = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_abrir_turno_en_caja_inexistente_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    admin = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(uuid.uuid4()), "fondo_inicial": "0"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_abrir_turno_con_fondo_inicial_negativo_da_422_de_pydantic(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)

    response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "-1"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_cerrar_turno_calcula_arqueo_y_devuelve_200(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "50000"},
        headers=headers,
    )
    session_id = open_response.json()["id"]

    await client.post(
        f"/api/v1/cash-sessions/{session_id}/movements",
        json={"tipo": "ingreso", "monto": "2000", "motivo": "Ingreso de prueba"},
        headers=headers,
    )

    close_response = await client.post(
        f"/api/v1/cash-sessions/{session_id}/close",
        json={"efectivo_contado": "52000"},
        headers=headers,
    )

    assert close_response.status_code == 200
    body = close_response.json()
    assert body["estado"] == "cerrada"
    assert body["efectivo_esperado"] == "52000.00"
    assert body["efectivo_contado"] == "52000.00"
    assert body["diferencia"] == "0.00"
    assert body["usuario_cierre_id"] == str(admin.id)
    assert body["cerrada_en"] is not None


@pytest.mark.asyncio
async def test_cerrar_turno_dos_veces_da_409(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]

    first_close = await client.post(
        f"/api/v1/cash-sessions/{session_id}/close", json={"efectivo_contado": "0"}, headers=headers
    )
    assert first_close.status_code == 200

    second_close = await client.post(
        f"/api/v1/cash-sessions/{session_id}/close", json={"efectivo_contado": "0"}, headers=headers
    )
    assert second_close.status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("tipo", ["ingreso", "egreso", "retiro"])
async def test_registrar_movimiento_manual_devuelve_201(
    client: AsyncClient, db_session: AsyncSession, tipo: str
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]

    response = await client.post(
        f"/api/v1/cash-sessions/{session_id}/movements",
        json={"tipo": tipo, "monto": "1500", "motivo": "Movimiento de prueba"},
        headers=headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["tipo"] == tipo
    assert body["monto"] == "1500.00"
    assert body["usuario_id"] == str(admin.id)


@pytest.mark.asyncio
async def test_registrar_movimiento_con_tipo_invalido_da_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]

    response = await client.post(
        f"/api/v1/cash-sessions/{session_id}/movements",
        json={"tipo": "deposito", "monto": "1000", "motivo": "Motivo"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_registrar_movimiento_en_turno_cerrado_da_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]
    await client.post(
        f"/api/v1/cash-sessions/{session_id}/close", json={"efectivo_contado": "0"}, headers=headers
    )

    response = await client.post(
        f"/api/v1/cash-sessions/{session_id}/movements",
        json={"tipo": "ingreso", "monto": "1000", "motivo": "Motivo"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_cash_session_devuelve_el_turno(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]

    response = await client.get(f"/api/v1/cash-sessions/{session_id}", headers=headers)
    assert response.status_code == 200
    assert response.json()["id"] == session_id


@pytest.mark.asyncio
async def test_get_cash_session_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    register_a = await make_cash_register(db_session, company_a, location_a)
    admin_a = await _admin(db_session, company_a, location_a)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register_a.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin_a),
    )
    session_id = open_response.json()["id"]

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b = await _admin(db_session, company_b, location_b)

    response = await client.get(f"/api/v1/cash-sessions/{session_id}", headers=auth_header_for(admin_b))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_cash_sessions_devuelve_pagina(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )

    response = await client.get("/api/v1/cash-sessions", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1


# --------------------------------------------------------------------------
# Desglose de turno (gap real cerrado antes del frontend de Caja,
# 08_MODULE_03_CAJA_SPEC.md §H): GET /{id}/payments y GET /{id}/movements —
# listas planas paginadas para armar el resumen de arqueo antes/durante el
# cierre, sin modificar el contrato ya testeado de POST /{id}/close.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_cash_session_payments_devuelve_pagina_con_propina_separada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_payment_via_http(
        client, db_session, precio_venta=Decimal("10000"), propina=Decimal("1500")
    )

    response = await client.get(
        f"/api/v1/cash-sessions/{ctx['cash_session_id']}/payments", headers=ctx["headers"]
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    payment = body["items"][0]
    assert payment["id"] == ctx["payment_id"]
    assert payment["monto"] == "10000.00"
    assert payment["propina"] == "1500.00"


@pytest.mark.asyncio
async def test_list_cash_session_payments_vacio_sin_pagos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]

    response = await client.get(f"/api/v1/cash-sessions/{session_id}/payments", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 0
    assert body["items"] == []


@pytest.mark.asyncio
async def test_list_cash_session_movements_devuelve_pagina(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin = await _admin(db_session, company, location)
    headers = auth_header_for(admin)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=headers,
    )
    session_id = open_response.json()["id"]
    await client.post(
        f"/api/v1/cash-sessions/{session_id}/movements",
        json={"tipo": "egreso", "monto": "500", "motivo": "Compra insumos"},
        headers=headers,
    )

    response = await client.get(f"/api/v1/cash-sessions/{session_id}/movements", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    movement = body["items"][0]
    assert movement["tipo"] == "egreso"
    assert movement["monto"] == "500.00"
    assert movement["motivo"] == "Compra insumos"


@pytest.mark.asyncio
async def test_list_cash_session_payments_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ctx = await _servida_order_with_payment_via_http(client, db_session, precio_venta=Decimal("10000"))

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b = await _admin(db_session, company_b, location_b)

    response = await client.get(
        f"/api/v1/cash-sessions/{ctx['cash_session_id']}/payments", headers=auth_header_for(admin_b)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_cash_session_movements_de_otra_empresa_da_404(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company_a = await make_company(db_session, razon_social="Empresa A")
    location_a = await make_location(db_session, company_a)
    register_a = await make_cash_register(db_session, company_a, location_a)
    admin_a = await _admin(db_session, company_a, location_a)

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register_a.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin_a),
    )
    session_id = open_response.json()["id"]

    company_b = await make_company(db_session, razon_social="Empresa B")
    location_b = await make_location(db_session, company_b)
    admin_b = await _admin(db_session, company_b, location_b)

    response = await client.get(
        f"/api/v1/cash-sessions/{session_id}/movements", headers=auth_header_for(admin_b)
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_cierre_de_turno_sigue_calculando_efectivo_esperado_correctamente_con_propina(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """No regresión (§5): el desglose por GET no reemplaza el cálculo de
    `efectivo_esperado` en el cierre, y la propina del pago no se filtra
    a ese cálculo (mismo criterio confirmado en
    `tests/application/test_payments_use_cases.py::
    test_propina_en_efectivo_no_participa_del_efectivo_esperado`, acá
    verificado de punta a punta vía HTTP)."""
    ctx = await _servida_order_with_payment_via_http(
        client, db_session, precio_venta=Decimal("10000"), propina=Decimal("2000")
    )

    close_response = await client.post(
        f"/api/v1/cash-sessions/{ctx['cash_session_id']}/close",
        json={"efectivo_contado": "10000"},
        headers=ctx["headers"],
    )
    assert close_response.status_code == 200
    body = close_response.json()
    assert body["efectivo_esperado"] == "10000.00"
    assert body["diferencia"] == "0.00"
