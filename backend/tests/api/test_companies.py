"""Tests de gestión de empresa (04_MODULE_01_SPEC.md §D.2)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_admin_puede_ver_y_editar_empresa(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session, razon_social="Restaurante Original")
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    get_response = await client.get("/api/v1/company", headers=auth_header_for(admin))
    assert get_response.status_code == 200
    assert get_response.json()["razon_social"] == "Restaurante Original"

    patch_response = await client.patch(
        "/api/v1/company",
        json={"razon_social": "Restaurante Renombrado"},
        headers=auth_header_for(admin),
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["razon_social"] == "Restaurante Renombrado"


@pytest.mark.asyncio
async def test_gerente_no_tiene_acceso_a_empresa(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    gerente, _ = await make_user(db_session, company, roles["GERENTE"], [location])

    response = await client.get("/api/v1/company", headers=auth_header_for(gerente))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_rut_invalido_es_rechazado(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.patch(
        "/api/v1/company", json={"rut": "11111111-2"}, headers=auth_header_for(admin)
    )
    assert response.status_code == 422
    assert "RUT inválido" in response.json()["detail"]


@pytest.mark.asyncio
async def test_razon_social_vacia_es_rechazada(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    admin, _ = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.patch(
        "/api/v1/company", json={"razon_social": "   "}, headers=auth_header_for(admin)
    )
    assert response.status_code == 422
