"""
Tests de autenticación end-to-end contra PostgreSQL real (gastroerp_test).
Cubre exactamente los casos exigidos por la autorización del Incremento 1.
"""

from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from jose import jwt as jose_jwt
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.core.config import get_settings
from tests.conftest import auth_header_for, make_company, make_location, make_user, seed_company


@pytest.mark.asyncio
async def test_login_correcto_devuelve_tokens(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, password = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": password}
    )

    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_contrasena_incorrecta(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, _password = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "clave-equivocada"}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Credenciales inválidas"


@pytest.mark.asyncio
async def test_login_usuario_inexistente(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"email": "nadie@test.com", "password": "cualquier-clave"}
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Credenciales inválidas"


@pytest.mark.asyncio
async def test_login_usuario_desactivado(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, password = await make_user(
        db_session, company, roles["ADMIN"], [location], activo=False
    )

    response = await client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": password}
    )

    assert response.status_code == 401
    assert "desactivada" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_rate_limiting_bloquea_tras_cinco_intentos_fallidos(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, _password = await make_user(db_session, company, roles["ADMIN"], [location])

    for _ in range(5):
        response = await client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": "clave-equivocada"}
        )
        assert response.status_code == 401

    response = await client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "clave-equivocada"}
    )
    assert response.status_code == 429


@pytest.mark.asyncio
async def test_access_token_valido_permite_acceder_a_endpoint_protegido(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, _password = await make_user(db_session, company, roles["ADMIN"], [location])

    response = await client.get("/api/v1/users", headers=auth_header_for(user))

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_token_invalido_es_rechazado(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/users", headers={"Authorization": "Bearer esto-no-es-un-token-valido"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_token_expirado_es_rechazado(client: AsyncClient, db_session: AsyncSession) -> None:
    company = await make_company(db_session)
    roles = await seed_company(db_session, company)
    user, _password = await make_user(db_session, company, roles["ADMIN"], [])

    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "company_id": str(company.id),
        "role_id": str(roles["ADMIN"].id),
        "type": "access",
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
    }
    expired_token = jose_jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )

    response = await client.get(
        "/api/v1/users", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_valido_rota_y_devuelve_nuevos_tokens(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    company = await make_company(db_session)
    location = await make_location(db_session, company)
    roles = await seed_company(db_session, company)
    user, password = await make_user(db_session, company, roles["ADMIN"], [location])

    login_response = await client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": password}
    )
    original_refresh = login_response.json()["refresh_token"]

    refresh_response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": original_refresh}
    )
    assert refresh_response.status_code == 200
    new_body = refresh_response.json()
    assert new_body["refresh_token"] != original_refresh

    # El token original ya fue rotado (revocado) y no puede reutilizarse.
    reuse_response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": original_refresh}
    )
    assert reuse_response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_invalido_es_rechazado(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "token-que-no-existe"}
    )
    assert response.status_code == 401
