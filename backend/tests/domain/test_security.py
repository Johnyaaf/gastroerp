"""Tests unitarios puros (sin BD) de hashing de contraseñas y JWT."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt as jose_jwt

from gastroerp.core.config import get_settings
from gastroerp.infrastructure.security.password import hash_password, verify_password
from gastroerp.infrastructure.security.tokens import (
    AccessTokenClaims,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
)


def test_hash_password_verifies_correct_password() -> None:
    hashed = hash_password("mi-clave-secreta")
    assert verify_password("mi-clave-secreta", hashed) is True


def test_hash_password_rejects_wrong_password() -> None:
    hashed = hash_password("mi-clave-secreta")
    assert verify_password("otra-clave", hashed) is False


def test_access_token_roundtrip() -> None:
    claims = AccessTokenClaims(
        sub=uuid.uuid4(), email="a@b.com", company_id=uuid.uuid4(), role_id=uuid.uuid4()
    )
    token = create_access_token(claims)
    decoded = decode_access_token(token)
    assert decoded == claims


def test_access_token_never_contains_permissions() -> None:
    """Decisión CERRADA: el JWT nunca lleva el array de permisos."""
    claims = AccessTokenClaims(
        sub=uuid.uuid4(), email="a@b.com", company_id=uuid.uuid4(), role_id=uuid.uuid4()
    )
    token = create_access_token(claims)
    settings = get_settings()
    raw_payload = jose_jwt.decode(
        token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
    )
    assert "permisos" not in raw_payload
    assert "permissions" not in raw_payload


def test_decode_rejects_expired_token() -> None:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(uuid.uuid4()),
        "email": "a@b.com",
        "company_id": str(uuid.uuid4()),
        "role_id": str(uuid.uuid4()),
        "type": "access",
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
    }
    expired_token = jose_jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(expired_token)


def test_decode_rejects_malformed_token() -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token("esto-no-es-un-jwt-valido")


def test_refresh_token_is_hashed_deterministically() -> None:
    raw = generate_refresh_token()
    assert hash_refresh_token(raw) == hash_refresh_token(raw)
    assert hash_refresh_token(raw) != raw
