"""
Tests de RBAC de Caja (08_MODULE_03_CAJA_SPEC.md §G, §L "Permisos"): un test
positivo y uno negativo (vía matriz parametrizada) por cada uno de los 4
códigos con caso de uso real en este incremento. `payments.create`,
`payments.void`, `payments.void_after_close` y `orders.close` se verifican
solo a nivel de preset (§G) — sin endpoint que los ejerza hasta el
Incremento 2.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.permissions.catalog import PERMISSION_CODES, ROLE_PERMISSION_PRESETS
from tests.conftest import auth_header_for, make_cash_register, make_company, make_location, make_user, seed_company

CASH_SESSIONS_PERMISSION_CODES = (
    "cash_sessions.open",
    "cash_sessions.close",
    "cash_sessions.view",
    "cash_sessions.manage_movements",
)

CAJA_PERMISSION_CODES = (
    *CASH_SESSIONS_PERMISSION_CODES,
    "payments.create",
    "payments.void",
    "payments.void_after_close",
    "orders.close",
)


def test_los_8_codigos_de_caja_estan_en_el_catalogo() -> None:
    for code in CAJA_PERMISSION_CODES:
        assert code in PERMISSION_CODES


@pytest.mark.parametrize(
    "role_code,expected_present,expected_absent",
    [
        ("ADMIN", CAJA_PERMISSION_CODES, ()),
        (
            "GERENTE",
            (*CASH_SESSIONS_PERMISSION_CODES, "payments.create", "payments.void", "orders.close"),
            ("payments.void_after_close",),
        ),
        (
            "CAJERO",
            (*CASH_SESSIONS_PERMISSION_CODES, "payments.create", "orders.close"),
            ("payments.void", "payments.void_after_close"),
        ),
        (
            "GARZON",
            ("cash_sessions.view", "payments.create", "orders.close"),
            (
                "cash_sessions.open",
                "cash_sessions.close",
                "cash_sessions.manage_movements",
                "payments.void",
                "payments.void_after_close",
            ),
        ),
        ("COCINA", (), CAJA_PERMISSION_CODES),
        ("BODEGA", (), CAJA_PERMISSION_CODES),
    ],
)
def test_preset_de_caja_por_rol_coincide_con_g(
    role_code: str, expected_present: tuple[str, ...], expected_absent: tuple[str, ...]
) -> None:
    preset = ROLE_PERMISSION_PRESETS[role_code]
    for code in expected_present:
        assert code in preset, f"{code} debería estar en el preset de {role_code}"
    for code in expected_absent:
        assert code not in preset, f"{code} NO debería estar en el preset de {role_code}"


async def _admin(db_session, company, location):
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])
    return admin, roles


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 201), ("GERENTE", 201), ("CAJERO", 201), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_sessions_open_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 200), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_sessions_close_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin),
    )
    session_id = open_response.json()["id"]

    response = await client.post(
        f"/api/v1/cash-sessions/{session_id}/close",
        json={"efectivo_contado": "0"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 200), ("GARZON", 200), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_sessions_view_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin),
    )

    response = await client.get("/api/v1/cash-sessions", headers=auth_header_for(actor_user))
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 200), ("GARZON", 200), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_sessions_list_payments_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    """§H (gap real cerrado antes del frontend de Caja): el desglose de
    pagos del turno usa el mismo permiso `cash_sessions.view` que el resto
    de las consultas de turno, no uno nuevo."""
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin),
    )
    session_id = open_response.json()["id"]

    response = await client.get(
        f"/api/v1/cash-sessions/{session_id}/payments", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 200), ("GERENTE", 200), ("CAJERO", 200), ("GARZON", 200), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_sessions_list_movements_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin),
    )
    session_id = open_response.json()["id"]

    response = await client.get(
        f"/api/v1/cash-sessions/{session_id}/movements", headers=auth_header_for(actor_user)
    )
    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_code,expected_status",
    [("ADMIN", 201), ("GERENTE", 201), ("CAJERO", 201), ("GARZON", 403), ("COCINA", 403), ("BODEGA", 403)],
)
async def test_cash_sessions_manage_movements_permisos_por_rol(
    client: AsyncClient, db_session: AsyncSession, role_code: str, expected_status: int
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    register = await make_cash_register(db_session, company, location)
    admin, roles = await _admin(db_session, company, location)
    actor_user, _ = await make_user(db_session, company, roles[role_code], [location])

    open_response = await client.post(
        "/api/v1/cash-sessions",
        json={"cash_register_id": str(register.id), "fondo_inicial": "0"},
        headers=auth_header_for(admin),
    )
    session_id = open_response.json()["id"]

    response = await client.post(
        f"/api/v1/cash-sessions/{session_id}/movements",
        json={"tipo": "ingreso", "monto": "1000", "motivo": "Motivo de prueba"},
        headers=auth_header_for(actor_user),
    )
    assert response.status_code == expected_status
