"""Tests de medios de pago y terminales (04_MODULE_01_SPEC.md §D.12)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_admin_crea_medio_de_pago(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/payment-methods",
        json={"nombre": "Efectivo", "tipo": "efectivo"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201


@pytest.mark.asyncio
async def test_tipo_invalido_es_rechazado(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/payment-methods",
        json={"nombre": "Cripto", "tipo": "bitcoin"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_no_se_puede_desactivar_el_unico_medio_de_pago_activo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    create_response = await client.post(
        "/api/v1/payment-methods",
        json={"nombre": "Efectivo", "tipo": "efectivo"},
        headers=auth_header_for(admin),
    )
    pm_id = create_response.json()["id"]

    response = await client.post(
        f"/api/v1/payment-methods/{pm_id}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_se_puede_desactivar_medio_de_pago_si_queda_otro_activo(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    pm1 = (
        await client.post(
            "/api/v1/payment-methods",
            json={"nombre": "Efectivo", "tipo": "efectivo"},
            headers=auth_header_for(admin),
        )
    ).json()
    await client.post(
        "/api/v1/payment-methods",
        json={"nombre": "Débito", "tipo": "tarjeta"},
        headers=auth_header_for(admin),
    )

    response = await client.post(
        f"/api/v1/payment-methods/{pm1['id']}/deactivate", headers=auth_header_for(admin)
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_admin_crea_terminal(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/pos-terminals",
        json={"location_id": str(location.id), "nombre": "Terminal 1", "proveedor": "Transbank"},
        headers=auth_header_for(admin),
    )
    assert response.status_code == 201
    assert response.json()["proveedor"] == "Transbank"


@pytest.mark.asyncio
async def test_garzon_no_puede_crear_terminal(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    garzon, _ = await make_user(db_session, company, roles["GARZON"], [location])

    response = await client.post(
        "/api/v1/pos-terminals",
        json={"location_id": str(location.id), "nombre": "Terminal 1"},
        headers=auth_header_for(garzon),
    )
    assert response.status_code == 403
