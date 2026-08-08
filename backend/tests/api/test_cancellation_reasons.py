"""Tests del catálogo de motivos de cancelación (03_DATABASE.md §7)."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    auth_header_for,
    make_company,
    make_location,
    make_user,
    seed_company,
    seed_global_catalogs,
)


@pytest.mark.asyncio
async def test_cualquier_usuario_autenticado_puede_leer_motivos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await seed_global_catalogs(db_session)
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    cajero, _ = await make_user(db_session, company, roles["CAJERO"], [location])

    response = await client.get("/api/v1/cancellation-reasons", headers=auth_header_for(cajero))

    assert response.status_code == 200
    codigos = {r["codigo"] for r in response.json()}
    assert codigos == {
        "producto_preparado_insumos_usados",
        "insumos_recuperables",
        "error_preparacion",
        "otro",
    }


@pytest.mark.asyncio
async def test_no_autenticado_no_puede_leer_motivos(client: AsyncClient) -> None:
    response = await client.get("/api/v1/cancellation-reasons")
    assert response.status_code == 401
