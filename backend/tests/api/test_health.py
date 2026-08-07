"""
Test del endpoint de salud. No depende de base de datos real: valida
únicamente que la app FastAPI responde, lo cual confirma que la Fase 1
(arquitectura ejecutable) quedó correctamente montada.

El test de /api/v1/health/db (que sí requiere PostgreSQL) se agrega cuando
exista el entorno de test con base de datos real configurado (ver Fase 2).
"""

import pytest
from httpx import ASGITransport, AsyncClient

from gastroerp.main import gastroerp


@pytest.mark.asyncio
async def test_health_check_returns_ok() -> None:
    transport = ASGITransport(app=gastroerp)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "gastroerp-api"}
